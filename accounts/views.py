"""Views for authentication, password reset, and the authenticated landing screen."""

from urllib.parse import urlparse

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import (
    LoginView,
    LogoutView,
    PasswordChangeView,
    PasswordResetCompleteView,
    PasswordResetConfirmView,
)
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse_lazy
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views.decorators.http import require_GET
from django.views.generic import FormView, TemplateView

from workouts.suggestions import build_same_day_workout_suggestion

from .forms import (
    EmailPasswordResetForm,
    LoginForm,
    ProfileUpdateForm,
    RegisterForm,
    StyledPasswordChangeForm,
    StyledSetPasswordForm,
)

DEV_RESET_URL_SESSION_KEY = "dev_password_reset_url"
WELCOME_HERO_EXPANDED_SESSION_KEY = "welcome_hero_expanded"


@require_GET
def health_check(request):
    """Lightweight readiness probe for Render health checks."""
    return JsonResponse({"status": "ok"})


@login_required
@require_GET
def home(request):
    """Authenticated Dashboard screen shown immediately after login."""
    welcome_hero_expanded = bool(
        request.session.pop(WELCOME_HERO_EXPANDED_SESSION_KEY, False)
    )
    referer = request.META.get("HTTP_REFERER", "")
    if welcome_hero_expanded and referer:
        ref_path = urlparse(referer).path or ""
        if ref_path and ref_path not in ("/login/", "/register/"):
            welcome_hero_expanded = False

    workout_suggestion = build_same_day_workout_suggestion(
        request.user,
        timezone.localdate(),
    )
    return render(
        request,
        "accounts/home.html",
        {
            "workout_suggestion": workout_suggestion,
            "welcome_hero_expanded": welcome_hero_expanded,
        },
    )


@login_required
def profile_update(request):
    """Allow the signed-in user to update their account profile details."""
    if request.method == "POST":
        form = ProfileUpdateForm(request.POST, instance=request.user)
        if form.is_valid():
            form.save()
            messages.success(request, "Profile updated successfully.")
            return redirect("accounts:profile")
    else:
        form = ProfileUpdateForm(instance=request.user)

    return render(request, "accounts/profile.html", {"form": form})


@method_decorator(login_required, name="dispatch")
class CustomPasswordChangeView(PasswordChangeView):
    """Allow an authenticated user to change their password."""

    template_name = "accounts/change_password.html"
    form_class = StyledPasswordChangeForm
    success_url = reverse_lazy("accounts:home")

    def form_valid(self, form):
        messages.success(self.request, "Password changed successfully.")
        return super().form_valid(form)


class CustomLoginView(LoginView):
    """Render and process user login with redirect if already signed in."""

    template_name = "accounts/login.html"
    authentication_form = LoginForm
    redirect_authenticated_user = True

    def form_valid(self, form):
        messages.success(self.request, "Login successful!")
        self.request.session[WELCOME_HERO_EXPANDED_SESSION_KEY] = True
        return super().form_valid(form)


def register_view(request):
    """Create a new user account, sign them in, and land on the welcome screen."""
    if request.user.is_authenticated:
        return redirect("accounts:home")

    if request.method == "POST":
        form = RegisterForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user, backend="django.contrib.auth.backends.ModelBackend")
            request.session[WELCOME_HERO_EXPANDED_SESSION_KEY] = True
            messages.success(request, "Account created. Login successful!")
            return redirect("accounts:home")
    else:
        form = RegisterForm()

    return render(request, "accounts/register.html", {"form": form})


class CustomLogoutView(LogoutView):
    """Sign out via POST and show a clean confirmation message."""

    def post(self, request, *args, **kwargs):
        if request.user.is_authenticated:
            messages.info(request, "You have been signed out.")
        return super().post(request, *args, **kwargs)


class ForgotPasswordView(FormView):
    """Verify the user's registered email and trigger a password reset link."""

    template_name = "accounts/password_reset_form.html"
    form_class = EmailPasswordResetForm
    success_url = reverse_lazy("accounts:password_reset_done")

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated:
            return redirect("accounts:home")
        return super().dispatch(request, *args, **kwargs)

    def get_initial(self):
        initial = super().get_initial()
        prefill = self.request.GET.get("email", "").strip()
        if "@" in prefill:
            initial["email"] = prefill
        return initial

    def form_valid(self, form):
        reset_urls = form.save(
            request=self.request,
            use_https=self.request.is_secure(),
            from_email=settings.DEFAULT_FROM_EMAIL,
        )
        if settings.DEBUG and reset_urls:
            self.request.session[DEV_RESET_URL_SESSION_KEY] = reset_urls[0]
        else:
            self.request.session.pop(DEV_RESET_URL_SESSION_KEY, None)
        return super().form_valid(form)


class ForgotPasswordDoneView(TemplateView):
    """Confirmation screen after requesting a password reset."""

    template_name = "accounts/password_reset_done.html"

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated:
            return redirect("accounts:home")
        return super().dispatch(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        dev_reset_url = (
            self.request.session.pop(DEV_RESET_URL_SESSION_KEY, None)
            if settings.DEBUG
            else None
        )
        context["dev_reset_url"] = dev_reset_url
        return context


class ForgotPasswordConfirmView(PasswordResetConfirmView):
    """Validate reset token and let the user set a new password."""

    template_name = "accounts/password_reset_confirm.html"
    form_class = StyledSetPasswordForm
    success_url = reverse_lazy("accounts:password_reset_complete")


class ForgotPasswordCompleteView(PasswordResetCompleteView):
    """Confirmation screen after password has been reset."""

    template_name = "accounts/password_reset_complete.html"
