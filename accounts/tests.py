"""Tests for authentication flows, password reset, and the landing page."""

import re
from datetime import date
from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core import mail
from django.test import TestCase, override_settings
from django.urls import reverse

from workouts.models import WorkoutLog, WorkoutSet, WorkoutSplit

User = get_user_model()


class HealthCheckTests(TestCase):
    """Verify the Render health check endpoint responds without auth."""

    def test_health_check_returns_ok(self):
        response = self.client.get(reverse("health_check"))
        self.assertEqual(response.status_code, 200)
        self.assertJSONEqual(response.content, {"status": "ok"})


class LandingPageAccessTests(TestCase):
    """Verify access control and content of the authenticated landing screen."""

    def test_unauthenticated_home_redirects_to_login(self):
        response = self.client.get(reverse("accounts:home"))
        self.assertRedirects(
            response,
            f"{reverse('accounts:login')}?next={reverse('accounts:home')}",
        )

    def test_authenticated_home_displays_welcome_banner(self):
        user = User.objects.create_user(
            username="athlete01",
            email="athlete01@example.com",
            password="StrongGymPassword!99",
        )
        self.client.force_login(user)

        response = self.client.get(reverse("accounts:home"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Welcome to Body Build Tracking")
        self.assertContains(response, "Every set, rep, and body check-in in one place.")
        self.assertContains(response, "Log workouts, exercise sets, reps, and weight per set")
        self.assertContains(response, "Analytics dashboard")
        self.assertNotContains(response, "PostgreSQL")
        self.assertContains(response, "gym-bg-pattern")
        self.assertNotContains(response, "Signed in as @")
        self.assertNotContains(response, '<div class="sidebar-label">Menu</div>')
        self.assertContains(response, "athlete01")
        self.assertContains(response, "Dashboard")
        self.assertContains(response, "Workout Tracking")
        self.assertContains(response, "Workout History")
        self.assertContains(response, "Progress Tracking")
        self.assertContains(response, "Update Profile")
        self.assertContains(response, "Change Password")

    def test_welcome_banner_open_on_login_and_collapsed_from_other_tabs(self):
        User.objects.create_user(
            username="tab_user",
            email="tabuser@example.com",
            password="StrongGymPassword!99",
        )

        # Fresh login opens the welcome banner with a minus collapse toggle.
        login_resp = self.client.post(
            reverse("accounts:login"),
            {"username": "tab_user", "password": "StrongGymPassword!99"},
            follow=True,
        )
        self.assertEqual(login_resp.status_code, 200)
        self.assertTrue(login_resp.context["welcome_hero_expanded"])
        self.assertNotContains(login_resp, "welcome-hero is-collapsed")
        self.assertContains(login_resp, 'aria-expanded="true"')

        # Revisiting Dashboard from another tab collapses it with a plus toggle.
        tab_resp = self.client.get(
            reverse("accounts:home"),
            HTTP_REFERER="http://testserver/analytics/",
        )
        self.assertEqual(tab_resp.status_code, 200)
        self.assertFalse(tab_resp.context["welcome_hero_expanded"])
        self.assertContains(tab_resp, "welcome-hero is-collapsed")
        self.assertContains(tab_resp, "welcome-hero-body\" data-collapse-body hidden")

        # Even if login redirected to ?next=/workouts/, switching to Dashboard stays collapsed.
        self.client.post(reverse("accounts:logout"))
        self.client.post(
            reverse("accounts:login"),
            {
                "username": "tab_user",
                "password": "StrongGymPassword!99",
                "next": reverse("workouts:workout_tracking"),
            },
        )
        from_workouts = self.client.get(
            reverse("accounts:home"),
            HTTP_REFERER="http://testserver/workouts/",
        )
        self.assertFalse(from_workouts.context["welcome_hero_expanded"])
        self.assertContains(from_workouts, "welcome-hero is-collapsed")


class RegisterViewTests(TestCase):
    """Verify user registration validation and post-signup landing flow."""

    def test_register_page_renders(self):
        response = self.client.get(reverse("accounts:register"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Create Account")
        self.assertNotContains(response, "Every set, rep, and body check-in in one place.")
        self.assertNotContains(response, "Build your training log from day one.")

    def test_valid_registration_logs_in_and_redirects_to_welcome_screen(self):
        response = self.client.post(
            reverse("accounts:register"),
            {
                "username": "iron_lifter",
                "email": "Lifter@Example.com",
                "password1": "StrongGymPassword!99",
                "password2": "StrongGymPassword!99",
            },
            follow=True,
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["user"].is_authenticated)
        self.assertContains(response, "Welcome to Body Build Tracking")
        self.assertContains(response, "Login successful!")
        self.assertContains(response, "data-dismiss-alert")

        created = User.objects.get(username="iron_lifter")
        self.assertEqual(created.email, "lifter@example.com")

    def test_duplicate_email_case_insensitive_is_rejected(self):
        User.objects.create_user(
            username="existing_user",
            email="lifter@example.com",
            password="StrongGymPassword!99",
        )

        response = self.client.post(
            reverse("accounts:register"),
            {
                "username": "new_user",
                "email": "LIFTER@example.com",
                "password1": "StrongGymPassword!99",
                "password2": "StrongGymPassword!99",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.filter(username="new_user").exists())
        self.assertContains(response, "An account with this email already exists.")

    def test_duplicate_username_case_insensitive_is_rejected(self):
        User.objects.create_user(
            username="IronUser",
            email="one@example.com",
            password="StrongGymPassword!99",
        )

        response = self.client.post(
            reverse("accounts:register"),
            {
                "username": "ironuser",
                "email": "two@example.com",
                "password1": "StrongGymPassword!99",
                "password2": "StrongGymPassword!99",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(User.objects.count(), 1)
        self.assertContains(response, "This username is already taken.")

    def test_authenticated_user_visiting_register_redirects_home(self):
        user = User.objects.create_user(
            username="signed_in",
            email="signed@example.com",
            password="StrongGymPassword!99",
        )
        self.client.force_login(user)

        response = self.client.get(reverse("accounts:register"))
        self.assertRedirects(response, reverse("accounts:home"))


class LoginAndLogoutTests(TestCase):
    """Verify login by username or email, invalid credentials, and POST-only logout."""

    def setUp(self):
        self.user = User.objects.create_user(
            username="gym_pro",
            email="gympro@example.com",
            password="StrongGymPassword!99",
        )

    def test_login_page_renders(self):
        response = self.client.get(reverse("accounts:login"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Sign In")
        self.assertContains(response, "Log in here to access GymBook.")
        self.assertContains(response, "gym-body-avatar")
        self.assertContains(response, "gym-avatar.jpg")
        self.assertNotContains(response, "Forgot Password?")
        self.assertNotContains(response, "Step 1")
        self.assertNotContains(response, "Every set, rep, and body check-in in one place.")

    def test_login_with_username_shows_welcome_screen(self):
        response = self.client.post(
            reverse("accounts:login"),
            {
                "username": "gym_pro",
                "password": "StrongGymPassword!99",
            },
            follow=True,
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["user"].is_authenticated)
        self.assertContains(response, "Welcome to Body Build Tracking")
        self.assertContains(response, "Login successful!")
        self.assertContains(response, "data-dismiss-alert")

    def test_login_with_email_case_insensitive_shows_welcome_screen(self):
        response = self.client.post(
            reverse("accounts:login"),
            {
                "username": "GymPro@Example.com",
                "password": "StrongGymPassword!99",
            },
            follow=True,
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["user"].is_authenticated)
        self.assertContains(response, "Welcome to Body Build Tracking")
        self.assertContains(response, "Login successful!")
        self.assertContains(response, "data-dismiss-alert")

    def test_invalid_password_with_username_shows_forgot_password_without_prefill(self):
        response = self.client.post(
            reverse("accounts:login"),
            {
                "username": "gym_pro",
                "password": "WrongPassword!00",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.context["user"].is_authenticated)
        self.assertContains(response, "Forgot Password?")
        self.assertNotContains(response, "?email=")

    def test_invalid_password_with_email_prefills_forgot_password_link(self):
        response = self.client.post(
            reverse("accounts:login"),
            {
                "username": "gympro@example.com",
                "password": "WrongPassword!00",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.context["user"].is_authenticated)
        self.assertContains(response, "Forgot Password?")
        self.assertContains(
            response,
            f"{reverse('accounts:password_reset')}?email=gympro%40example.com",
        )

    def test_authenticated_user_visiting_login_redirects_home(self):
        self.client.force_login(self.user)
        response = self.client.get(reverse("accounts:login"))
        self.assertRedirects(response, reverse("accounts:home"))

    def test_logout_requires_post(self):
        self.client.force_login(self.user)
        response = self.client.get(reverse("accounts:logout"))
        self.assertEqual(response.status_code, 405)

    def test_post_logout_signs_user_out_and_redirects_to_login(self):
        self.client.force_login(self.user)
        response = self.client.post(reverse("accounts:logout"), follow=True)
        self.assertRedirects(response, reverse("accounts:login"))
        self.assertFalse(response.context["user"].is_authenticated)
        self.assertContains(response, "You have been signed out.")


class ForgotPasswordTests(TestCase):
    """Verify forgot-password flow requires a valid registered email present in the DB."""

    def setUp(self):
        self.user = User.objects.create_user(
            username="reset_athlete",
            email="reset@example.com",
            password="InitialPassword!99",
        )

    def _extract_reset_path(self, email_body):
        match = re.search(r"https?://[^/\s]+(/reset/[^\s]+)", email_body)
        self.assertIsNotNone(match)
        return match.group(1)

    def test_forgot_password_prefills_email_query_param_only(self):
        response = self.client.get(
            f"{reverse('accounts:password_reset')}?email=reset@example.com"
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'value="reset@example.com"')

        non_email_response = self.client.get(
            f"{reverse('accounts:password_reset')}?email=reset_athlete"
        )
        self.assertEqual(non_email_response.status_code, 200)
        self.assertNotContains(non_email_response, 'value="reset_athlete"')

    def test_username_instead_of_email_is_rejected(self):
        response = self.client.post(
            reverse("accounts:password_reset"),
            {"email": "reset_athlete"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(mail.outbox), 0)
        self.assertContains(response, "Enter a valid email address.")

    def test_unregistered_email_not_in_db_is_rejected(self):
        response = self.client.post(
            reverse("accounts:password_reset"),
            {"email": "missing@example.com"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(mail.outbox), 0)
        self.assertContains(
            response,
            "No active account was found with this email address.",
        )

    def test_reset_password_by_registered_email_full_flow(self):
        response = self.client.post(
            reverse("accounts:password_reset"),
            {"email": "RESET@Example.com"},
            follow=True,
        )
        self.assertRedirects(response, reverse("accounts:password_reset_done"))
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["reset@example.com"])

        reset_path = self._extract_reset_path(mail.outbox[0].body)
        confirm_page = self.client.get(reset_path, follow=True)
        self.assertEqual(confirm_page.status_code, 200)
        self.assertContains(confirm_page, "Set New Password")

        final_url = confirm_page.redirect_chain[-1][0]
        complete_response = self.client.post(
            final_url,
            {
                "new_password1": "BrandNewGymPass!77",
                "new_password2": "BrandNewGymPass!77",
            },
            follow=True,
        )
        self.assertRedirects(complete_response, reverse("accounts:password_reset_complete"))
        self.assertContains(complete_response, "Password Updated")

        old_login = self.client.post(
            reverse("accounts:login"),
            {"username": "reset_athlete", "password": "InitialPassword!99"},
        )
        self.assertFalse(old_login.context["user"].is_authenticated)

        new_login = self.client.post(
            reverse("accounts:login"),
            {"username": "reset_athlete", "password": "BrandNewGymPass!77"},
            follow=True,
        )
        self.assertTrue(new_login.context["user"].is_authenticated)
        self.assertContains(new_login, "Welcome to Body Build Tracking")

    @override_settings(DEBUG=False)
    def test_production_mode_never_exposes_dev_reset_link(self):
        response = self.client.post(
            reverse("accounts:password_reset"),
            {"email": "reset@example.com"},
            follow=True,
        )
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "Open Password Reset Link")
        self.assertEqual(len(mail.outbox), 1)

    @override_settings(DEBUG=True)
    def test_debug_mode_shows_local_dev_preview_link(self):
        response = self.client.post(
            reverse("accounts:password_reset"),
            {"email": "reset@example.com"},
            follow=True,
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Open Password Reset Link")

    def test_invalid_reset_token_shows_error_state(self):
        response = self.client.get(
            reverse(
                "accounts:password_reset_confirm",
                kwargs={"uidb64": "invalid", "token": "bad-token"},
            )
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Reset Link Invalid")


class WorkspaceNavigationAndAccountMenuTests(TestCase):
    """Verify sidebar pages, Update Profile, and Change Password workflows."""

    def setUp(self):
        self.user = User.objects.create_user(
            username="nav_athlete",
            email="nav@example.com",
            password="StrongGymPassword!99",
        )

    def test_sidebar_pages_require_authentication(self):
        for route_name in (
            "analytics:dashboard",
            "workouts:workout_tracking",
            "workouts:workout_history",
            "accounts:progress_tracking",
            "accounts:profile",
            "accounts:password_change",
        ):
            response = self.client.get(reverse(route_name))
            self.assertRedirects(
                response,
                f"{reverse('accounts:login')}?next={reverse(route_name)}",
            )

    def test_progress_tracking_page_renders_info(self):
        self.client.force_login(self.user)
        response = self.client.get(reverse("accounts:progress_tracking"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Progress Tracking")
        self.assertContains(response, "data-dismiss-note")
        self.assertContains(response, "Select Your Progress Plan")
        self.assertContains(response, "Weekly")
        self.assertContains(response, "Monthly")

    def test_update_profile_saves_changes(self):
        self.client.force_login(self.user)
        response = self.client.post(
            reverse("accounts:profile"),
            {
                "username": "nav_athlete_updated",
                "first_name": "Manohar",
                "last_name": "Reddy",
                "email": "UPDATED@Example.com",
            },
            follow=True,
        )
        self.assertRedirects(response, reverse("accounts:profile"))
        self.assertContains(response, "Profile updated successfully.")
        self.user.refresh_from_db()
        self.assertEqual(self.user.username, "nav_athlete_updated")
        self.assertEqual(self.user.first_name, "Manohar")
        self.assertEqual(self.user.email, "updated@example.com")

    def test_change_password_updates_credentials(self):
        self.client.force_login(self.user)
        response = self.client.post(
            reverse("accounts:password_change"),
            {
                "old_password": "StrongGymPassword!99",
                "new_password1": "EvenStrongerPass!88",
                "new_password2": "EvenStrongerPass!88",
            },
            follow=True,
        )
        self.assertRedirects(response, reverse("accounts:home"))
        self.assertContains(response, "Password changed successfully.")
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("EvenStrongerPass!88"))


class DashboardWorkoutSuggestionTests(TestCase):
    """Verify Dashboard shows same-weekday last workout notification cards with images and sets."""

    def setUp(self):
        self.user = User.objects.create_user(
            username="tuesday_lifter",
            email="tuesday@example.com",
            password="StrongGymPassword!99",
        )
        self.other_user = User.objects.create_user(
            username="other_lifter",
            email="other@example.com",
            password="StrongGymPassword!99",
        )
        self.home_url = reverse("accounts:home")

    def test_tuesday_dashboard_suggests_last_tuesday_back_variations_with_images_and_weights(self):
        WorkoutSplit.objects.create(
            user=self.user,
            day_of_week=1,  # Tuesday
            selected_splits=["back"],
        )

        # Last Tuesday (2026-12-15): 3 Back variations with weights and reps.
        last_tuesday = date(2026, 12, 15)
        log1 = WorkoutLog.objects.create(
            user=self.user,
            date=last_tuesday,
            category_key="back",
            variation_name="Pull-Ups",
        )
        WorkoutSet.objects.create(workout_log=log1, set_number=1, weight_kg=Decimal("0"), reps=12)
        WorkoutSet.objects.create(workout_log=log1, set_number=2, weight_kg=Decimal("10"), reps=10)

        log2 = WorkoutLog.objects.create(
            user=self.user,
            date=last_tuesday,
            category_key="back",
            variation_name="Wide-Grip Lat Pulldown",
        )
        WorkoutSet.objects.create(workout_log=log2, set_number=1, weight_kg=Decimal("45"), reps=12)
        WorkoutSet.objects.create(workout_log=log2, set_number=2, weight_kg=Decimal("55"), reps=10)

        log3 = WorkoutLog.objects.create(
            user=self.user,
            date=last_tuesday,
            category_key="back",
            variation_name="Barbell Bent-Over Row",
        )
        WorkoutSet.objects.create(workout_log=log3, set_number=1, weight_kg=Decimal("60"), reps=8)

        # Monday workout and another user's Tuesday log must NOT appear in Tuesday suggestion.
        monday_log = WorkoutLog.objects.create(
            user=self.user,
            date=date(2026, 12, 21),
            category_key="chest",
            variation_name="Flat Barbell Bench Press",
        )
        WorkoutSet.objects.create(workout_log=monday_log, set_number=1, weight_kg=Decimal("80"), reps=5)

        other_log = WorkoutLog.objects.create(
            user=self.other_user,
            date=last_tuesday,
            category_key="legs",
            variation_name="Barbell Back Squat",
        )
        WorkoutSet.objects.create(workout_log=other_log, set_number=1, weight_kg=Decimal("120"), reps=5)

        self.client.force_login(self.user)
        with patch("accounts.views.timezone.localdate", return_value=date(2026, 12, 22)):
            response = self.client.get(self.home_url)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Tuesday Workout Reminder")
        self.assertContains(response, "On Last Tuesday (Dec 15, 2026), your workout was Back")
        self.assertContains(response, "3 variations")
        self.assertContains(response, "Pull-Ups")
        self.assertContains(response, "Wide-Grip Lat Pulldown")
        self.assertContains(response, "Barbell Bent-Over Row")
        self.assertContains(response, "images/exercises/pull-ups.jpg")
        self.assertContains(response, "images/exercises/wide-grip-lat-pulldown.jpg")
        self.assertContains(response, "images/exercises/barbell-bent-over-row.jpg")
        self.assertContains(response, "45 kg &times; 12 reps")
        self.assertContains(response, "55 kg &times; 10 reps")
        self.assertContains(response, "60 kg &times; 8 reps")
        self.assertContains(response, "12 reps")
        self.assertContains(response, "10 kg &times; 10 reps")
        self.assertContains(response, "data-collapse-toggle")
        self.assertContains(response, f"{reverse('workouts:workout_tracking')}?date=2026-12-22")
        self.assertNotContains(response, "Flat Barbell Bench Press")
        self.assertNotContains(response, "Barbell Back Squat")

    def test_dashboard_handles_planned_split_without_history_and_cardio_abs_and_logged_today(self):
        # Planned Tuesday split with no prior history shows helpful plan reminder.
        WorkoutSplit.objects.create(
            user=self.user,
            day_of_week=1,
            selected_splits=["core", "cardio"],
        )
        self.client.force_login(self.user)
        with patch("accounts.views.timezone.localdate", return_value=date(2026, 12, 22)):
            planned_only = self.client.get(self.home_url)
        self.assertContains(planned_only, "Scheduled Plan:")
        self.assertContains(planned_only, "Abs / Core")

        # Previous Tuesday (2 weeks ago) had bodyweight Abs + Cardio; Today has same Abs already logged.
        prev_tuesday = date(2026, 12, 8)
        abs_past = WorkoutLog.objects.create(
            user=self.user,
            date=prev_tuesday,
            category_key="core",
            variation_name="Hanging Leg Raises",
        )
        WorkoutSet.objects.create(workout_log=abs_past, set_number=1, weight_kg=Decimal("0"), reps=15)
        WorkoutLog.objects.create(
            user=self.user,
            date=prev_tuesday,
            category_key="cardio",
            variation_name="Incline Treadmill Walk",
            duration_minutes=30,
        )

        # Log Hanging Leg Raises today too so card reflects Logged Today status.
        today = date(2026, 12, 22)
        abs_today = WorkoutLog.objects.create(
            user=self.user,
            date=today,
            category_key="core",
            variation_name="Hanging Leg Raises",
        )
        WorkoutSet.objects.create(workout_log=abs_today, set_number=1, weight_kg=Decimal("0"), reps=16)

        with patch("accounts.views.timezone.localdate", return_value=today):
            resp = self.client.get(self.home_url)

        self.assertContains(resp, "On Previous Tuesday (Dec 08, 2026), your workout was Abs / Core &amp; Cardio")
        self.assertContains(resp, "images/exercises/hanging-leg-raises.jpg")
        self.assertContains(resp, "images/exercises/incline-treadmill-walk.jpg")
        self.assertContains(resp, "30 min")
        self.assertContains(resp, "15 reps")
        self.assertContains(resp, "Edit Today")
