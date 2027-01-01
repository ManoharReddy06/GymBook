"""Authentication and password reset forms for GymBook."""

import logging

from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import (
    AuthenticationForm,
    PasswordChangeForm,
    SetPasswordForm,
    UserCreationForm,
)
from django.contrib.auth.tokens import default_token_generator
from django.contrib.sites.shortcuts import get_current_site
from django.core.exceptions import ValidationError
from django.core.mail import EmailMultiAlternatives
from django.template import loader
from django.urls import reverse
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode

logger = logging.getLogger(__name__)
User = get_user_model()


class RegisterForm(UserCreationForm):
    """User registration form requiring a unique username and email."""

    email = forms.EmailField(
        required=True,
        max_length=254,
        widget=forms.EmailInput(
            attrs={
                "class": "form-input",
                "placeholder": "you@example.com",
                "autocomplete": "email",
            }
        ),
    )

    class Meta(UserCreationForm.Meta):
        model = User
        fields = ("username", "email")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["username"].widget.attrs.update(
            {
                "class": "form-input",
                "placeholder": "Choose a username",
                "autocomplete": "username",
            }
        )
        self.fields["password1"].widget.attrs.update(
            {
                "class": "form-input",
                "placeholder": "Create a strong password",
                "autocomplete": "new-password",
            }
        )
        self.fields["password2"].widget.attrs.update(
            {
                "class": "form-input",
                "placeholder": "Confirm your password",
                "autocomplete": "new-password",
            }
        )

    def clean_username(self):
        username = self.cleaned_data.get("username", "").strip()
        if User.objects.filter(username__iexact=username).exists():
            raise ValidationError("This username is already taken.")
        return username

    def clean_email(self):
        email = self.cleaned_data.get("email", "").strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise ValidationError("An account with this email already exists.")
        return email

    def save(self, commit=True):
        user = super().save(commit=False)
        user.email = self.cleaned_data["email"]
        if commit:
            user.save()
        return user


class LoginForm(AuthenticationForm):
    """Sign-in form accepting either username or email."""

    error_messages = {
        **AuthenticationForm.error_messages,
        "invalid_login": (
            "Invalid username/email or password. Please check your details and try again."
        ),
    }

    username = forms.CharField(
        label="Username or Email",
        widget=forms.TextInput(
            attrs={
                "class": "form-input",
                "placeholder": "Enter your username or email",
                "autocomplete": "username",
                "autofocus": True,
            }
        ),
    )
    password = forms.CharField(
        label="Password",
        strip=False,
        widget=forms.PasswordInput(
            attrs={
                "class": "form-input",
                "placeholder": "Enter your password",
                "autocomplete": "current-password",
            }
        ),
    )

    def clean(self):
        identifier = self.cleaned_data.get("username", "").strip()
        if identifier and not User.objects.filter(username=identifier).exists():
            matched_users = User.objects.filter(email__iexact=identifier)
            if matched_users.count() == 1:
                self.cleaned_data["username"] = matched_users.first().get_username()
        return super().clean()


class EmailPasswordResetForm(forms.Form):
    """Password reset form requiring a valid registered email present in the database."""

    email = forms.EmailField(
        label="Registered Email",
        max_length=254,
        widget=forms.EmailInput(
            attrs={
                "class": "form-input",
                "placeholder": "Enter your registered email address",
                "autocomplete": "email",
                "autofocus": True,
            }
        ),
    )

    def get_users(self, email):
        """Return active users matching the registered email address."""
        cleaned = email.strip().lower()
        if not cleaned:
            return []
        email_field_name = User.get_email_field_name()
        active_users = User._default_manager.filter(
            **{f"{email_field_name}__iexact": cleaned, "is_active": True}
        )
        return [user for user in active_users if user.has_usable_password()]

    def clean_email(self):
        email = self.cleaned_data.get("email", "").strip().lower()
        if not self.get_users(email):
            raise ValidationError(
                "No active account was found with this email address. "
                "Please enter the email you provided during registration."
            )
        return email

    def send_mail(
        self,
        subject_template_name,
        email_template_name,
        context,
        from_email,
        to_email,
    ):
        """Render and send a password reset email via the configured mailer."""
        subject = "".join(loader.render_to_string(subject_template_name, context).splitlines())
        body = loader.render_to_string(email_template_name, context)
        email_message = EmailMultiAlternatives(subject, body, from_email, [to_email])
        try:
            email_message.send()
        except Exception:
            logger.exception(
                "Failed to send password reset email to user pk=%s", context["user"].pk
            )

    def save(
        self,
        *,
        request,
        use_https=False,
        from_email=None,
        token_generator=default_token_generator,
        subject_template_name="accounts/password_reset_subject.txt",
        email_template_name="accounts/password_reset_email.txt",
    ):
        """Generate reset token(s), send reset email(s), and return relative reset URLs."""
        email = self.cleaned_data["email"]
        current_site = get_current_site(request)
        email_field_name = User.get_email_field_name()
        reset_urls = []

        for user in self.get_users(email):
            user_email = getattr(user, email_field_name)
            uid = urlsafe_base64_encode(force_bytes(user.pk))
            token = token_generator.make_token(user)
            reset_path = reverse(
                "accounts:password_reset_confirm",
                kwargs={"uidb64": uid, "token": token},
            )
            reset_urls.append(reset_path)
            context = {
                "email": user_email,
                "domain": current_site.domain,
                "site_name": current_site.name,
                "uid": uid,
                "user": user,
                "token": token,
                "protocol": "https" if use_https else "http",
                "reset_path": reset_path,
            }
            self.send_mail(
                subject_template_name,
                email_template_name,
                context,
                from_email,
                user_email,
            )

        return reset_urls


def _style_fields(form, field_specs):
    """Apply consistent CSS class, placeholder, and autocomplete attributes to form fields."""
    for field_name, placeholder, autocomplete in field_specs:
        if field_name in form.fields:
            form.fields[field_name].widget.attrs.update(
                {
                    "class": "form-input",
                    "placeholder": placeholder,
                    "autocomplete": autocomplete,
                }
            )


class StyledSetPasswordForm(SetPasswordForm):
    """Set-password form styled consistently for password reset confirmation."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _style_fields(
            self,
            [
                ("new_password1", "Enter a new password", "new-password"),
                ("new_password2", "Confirm your new password", "new-password"),
            ],
        )


class StyledPasswordChangeForm(PasswordChangeForm):
    """Authenticated password change form matching the app input styling."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _style_fields(
            self,
            [
                ("old_password", "Enter your current password", "current-password"),
                ("new_password1", "Enter a new password", "new-password"),
                ("new_password2", "Confirm your new password", "new-password"),
            ],
        )


class ProfileUpdateForm(forms.ModelForm):
    """Allow signed-in users to update their username, name, and email."""

    email = forms.EmailField(required=True, max_length=254)

    class Meta:
        model = User
        fields = ("username", "first_name", "last_name", "email")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _style_fields(
            self,
            [
                ("username", "Username", "username"),
                ("first_name", "First name", "given-name"),
                ("last_name", "Last name", "family-name"),
                ("email", "you@example.com", "email"),
            ],
        )

    def clean_username(self):
        username = self.cleaned_data.get("username", "").strip()
        if (
            User.objects.filter(username__iexact=username)
            .exclude(pk=self.instance.pk)
            .exists()
        ):
            raise ValidationError("This username is already taken.")
        return username

    def clean_email(self):
        email = self.cleaned_data.get("email", "").strip().lower()
        if (
            User.objects.filter(email__iexact=email)
            .exclude(pk=self.instance.pk)
            .exists()
        ):
            raise ValidationError("An account with this email already exists.")
        return email
