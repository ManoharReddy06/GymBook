"""Tests for Workout Tracking onboarding, 7-day cards, and split persistence."""

from datetime import date
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from .constants import DAYS_OF_WEEK
from .models import (
    WorkoutDateOverride,
    WorkoutLog,
    WorkoutPlanPreference,
    WorkoutSet,
    WorkoutSplit,
)

User = get_user_model()


class WorkoutSplitsFlowTests(TestCase):
    """Verify first-time split onboarding, per-day saves, and post-setup display."""

    def setUp(self):
        self.user = User.objects.create_user(
            username="split_lifter",
            email="splits@example.com",
            password="StrongGymPassword!99",
        )
        self.url = reverse("workouts:workout_tracking")

    def test_first_visit_shows_dismissible_note_and_seven_day_cards(self):
        self.client.force_login(self.user)
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "data-dismiss-note")
        self.assertContains(response, "Select Your Workout Splits")
        for day in DAYS_OF_WEEK:
            self.assertContains(response, day["name"])
        self.assertContains(response, "Chest")
        self.assertContains(response, "Back")
        self.assertContains(response, "Legs")
        self.assertContains(response, "Biceps")

    def test_saving_single_day_persists_splits_and_shows_saved_badges(self):
        self.client.force_login(self.user)
        response = self.client.post(
            self.url,
            {
                "action": "save_day",
                "day_of_week": "0",
                "splits": ["chest", "biceps", "invalid_key"],
                "custom_note": "Heavy Bench",
            },
            follow=True,
        )

        self.assertEqual(response.status_code, 200)
        split = WorkoutSplit.objects.get(user=self.user, day_of_week=0)
        self.assertEqual(split.selected_splits, ["chest", "biceps"])
        self.assertEqual(split.custom_note, "Heavy Bench")
        self.assertContains(response, "1 of 7 days saved")
        self.assertContains(response, "Chest")
        self.assertContains(response, "Biceps")
        self.assertContains(response, "Heavy Bench")

    def test_empty_day_submission_is_rejected(self):
        self.client.force_login(self.user)
        response = self.client.post(
            self.url,
            {
                "action": "save_day",
                "day_of_week": "1",
                "splits": [],
                "custom_note": "   ",
            },
            follow=True,
        )

        self.assertEqual(response.status_code, 200)
        self.assertFalse(WorkoutSplit.objects.filter(user=self.user, day_of_week=1).exists())
        self.assertContains(response, "Please select at least one split")

    def test_completing_setup_hides_onboarding_on_subsequent_visits(self):
        self.client.force_login(self.user)
        self.client.post(
            self.url,
            {
                "action": "save_day",
                "day_of_week": "0",
                "splits": ["chest", "triceps"],
            },
        )
        self.client.post(
            self.url,
            {
                "action": "complete_setup",
            },
            follow=True,
        )

        pref = WorkoutPlanPreference.objects.get(user=self.user)
        self.assertTrue(pref.setup_completed)

        # Simulate user logging out and logging back in, then opening Workout Tracking again.
        self.client.logout()
        self.client.force_login(self.user)
        revisit = self.client.get(self.url)

        self.assertEqual(revisit.status_code, 200)
        self.assertNotContains(revisit, "Select Your Workout Splits")
        self.assertContains(revisit, "Your Weekly Workout Splits")
        self.assertContains(revisit, "Monday Split")
        self.assertContains(revisit, "Chest")
        self.assertContains(revisit, "Triceps")

    def test_saving_all_seven_days_automatically_completes_setup(self):
        self.client.force_login(self.user)
        for day_idx in range(7):
            self.client.post(
                self.url,
                {
                    "action": "save_day",
                    "day_of_week": str(day_idx),
                    "splits": ["legs"] if day_idx != 6 else ["rest"],
                },
            )

        pref = WorkoutPlanPreference.objects.get(user=self.user)
        self.assertTrue(pref.setup_completed)

        response = self.client.get(self.url)
        self.assertNotContains(response, "Select Your Workout Splits")
        self.assertContains(response, "Sunday Split")

    def test_reopen_setup_allows_editing_splits_again(self):
        self.client.force_login(self.user)
        WorkoutSplit.objects.create(
            user=self.user,
            day_of_week=0,
            selected_splits=["back"],
        )
        WorkoutPlanPreference.objects.create(user=self.user, setup_completed=True)

        response = self.client.post(
            self.url,
            {"action": "reopen_setup"},
            follow=True,
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Select Your Workout Splits")
        self.assertContains(response, "Back")


class DateSelectionAndVariationsTests(TestCase):
    """Verify disabled-until-date variations, date unlocking, and edit-workout scopes."""

    def setUp(self):
        self.user = User.objects.create_user(
            username="variation_lifter",
            email="variations@example.com",
            password="StrongGymPassword!99",
        )
        self.url = reverse("workouts:workout_tracking")
        WorkoutPlanPreference.objects.create(user=self.user, setup_completed=True)
        WorkoutSplit.objects.create(
            user=self.user,
            day_of_week=0,  # Monday
            selected_splits=["chest", "biceps"],
        )
        WorkoutSplit.objects.create(
            user=self.user,
            day_of_week=6,  # Sunday
            selected_splits=["rest"],
        )

    def test_variations_appear_but_all_disabled_before_date_selected(self):
        self.client.force_login(self.user)
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Select the date to enter the split")
        self.assertContains(response, "Flat Barbell Bench Press")
        self.assertContains(response, "Flat Dumbbell Press")
        self.assertContains(response, "Incline Dumbbell Press")
        self.assertContains(response, "Decline Dumbbell Press")
        self.assertContains(response, "Incline Cable Flys")
        self.assertContains(response, "Decline Cable Flys")
        self.assertContains(response, "variation-category is-disabled")
        self.assertNotContains(response, "variation-category is-enabled")

    def test_selecting_monday_date_enables_only_chest_and_biceps(self):
        self.client.force_login(self.user)
        # 2026-12-14 is a Monday.
        response = self.client.get(f"{self.url}?date=2026-12-14")

        self.assertEqual(response.status_code, 200)
        sections = {
            sec["category_key"]: sec["is_enabled"]
            for sec in response.context["variation_sections"]
        }
        self.assertTrue(sections["chest"])
        self.assertTrue(sections["biceps"])
        self.assertFalse(sections["back"])
        self.assertFalse(sections["legs"])
        self.assertFalse(sections["shoulders"])
        self.assertFalse(sections["triceps"])

    def test_variation_cards_render_exercise_images_above_name_and_fallback(self):
        self.client.force_login(self.user)
        response = self.client.get(f"{self.url}?date=2026-12-14")

        self.assertEqual(response.status_code, 200)
        html = response.content.decode("utf-8")
        self.assertContains(response, "images/exercises/flat-barbell-bench-press.jpg")
        self.assertContains(response, "images/exercises/flat-dumbbell-press.jpg")
        self.assertContains(response, "images/exercises/decline-cable-flys.jpg")
        self.assertContains(response, "images/exercises/pec-deck-machine-fly.jpg")
        self.assertContains(response, "images/exercises/weighted-chest-dips.jpg")
        self.assertContains(response, "images/exercises/push-ups.jpg")
        self.assertContains(response, "images/exercises/pull-ups.jpg")
        self.assertContains(response, "images/exercises/wide-grip-lat-pulldown.jpg")
        self.assertContains(response, "images/exercises/barbell-bent-over-row.jpg")
        self.assertContains(response, "images/exercises/one-arm-dumbbell-row.jpg")
        self.assertContains(response, "images/exercises/seated-cable-row.jpg")
        self.assertContains(response, "images/exercises/t-bar-row.jpg")
        self.assertContains(response, "images/exercises/conventional-deadlift.jpg")
        self.assertContains(response, "images/exercises/straight-arm-pulldown.jpg")
        self.assertContains(response, "images/exercises/barbell-back-squat.jpg")
        self.assertContains(response, "images/exercises/barbell-front-squat.jpg")
        self.assertContains(response, "images/exercises/leg-press.jpg")
        self.assertContains(response, "images/exercises/romanian-deadlift-rdl.jpg")
        self.assertContains(response, "images/exercises/bulgarian-split-squat.jpg")
        self.assertContains(response, "images/exercises/walking-lunges.jpg")
        self.assertContains(response, "images/exercises/leg-extension.jpg")
        self.assertContains(response, "images/exercises/seated-lying-leg-curl.jpg")
        self.assertContains(response, "images/exercises/standing-calf-raises.jpg")
        self.assertContains(response, "images/exercises/overhead-barbell-press.jpg")
        self.assertContains(response, "images/exercises/seated-dumbbell-press.jpg")
        self.assertContains(response, "images/exercises/arnold-dumbbell-press.jpg")
        self.assertContains(response, "images/exercises/dumbbell-lateral-raises.jpg")
        self.assertContains(response, "images/exercises/cable-lateral-raises.jpg")
        self.assertContains(response, "images/exercises/dumbbell-front-raises.jpg")
        self.assertContains(response, "images/exercises/cable-face-pulls.jpg")
        self.assertContains(response, "images/exercises/reverse-pec-deck-fly.jpg")
        self.assertContains(response, "images/exercises/barbell-dumbbell-shrugs.jpg")
        self.assertContains(response, "images/exercises/barbell-bicep-curl.jpg")
        self.assertContains(response, "images/exercises/ez-bar-curl.jpg")
        self.assertContains(response, "images/exercises/alternating-dumbbell-curl.jpg")
        self.assertContains(response, "images/exercises/dumbbell-hammer-curl.jpg")
        self.assertContains(response, "images/exercises/incline-dumbbell-curl.jpg")
        self.assertContains(response, "images/exercises/preacher-curl.jpg")
        self.assertContains(response, "images/exercises/concentration-curl.jpg")
        self.assertContains(response, "images/exercises/cable-rope-bar-curl.jpg")
        self.assertContains(response, "images/exercises/cable-rope-pushdown.jpg")
        self.assertContains(response, "images/exercises/straight-bar-pushdown.jpg")
        self.assertContains(response, "images/exercises/overhead-dumbbell-extension.jpg")
        self.assertContains(response, "images/exercises/overhead-cable-rope-extension.jpg")
        self.assertContains(response, "images/exercises/ez-bar-skull-crushers.jpg")
        self.assertContains(response, "images/exercises/close-grip-bench-press.jpg")
        self.assertContains(response, "images/exercises/tricep-dips.jpg")
        self.assertContains(response, "images/exercises/dumbbell-tricep-kickbacks.jpg")
        self.assertContains(response, "images/exercises/hanging-leg-raises.jpg")
        self.assertContains(response, "images/exercises/cable-rope-crunches.jpg")
        self.assertContains(response, "images/exercises/decline-weighted-sit-ups.jpg")
        self.assertContains(response, "images/exercises/weighted-plank.jpg")
        self.assertContains(response, "images/exercises/russian-twists.jpg")
        self.assertContains(response, "images/exercises/ab-wheel-rollouts.jpg")
        self.assertContains(response, "images/exercises/incline-treadmill-walk.jpg")
        self.assertContains(response, "images/exercises/treadmill-hiit-sprints.jpg")
        self.assertContains(response, "images/exercises/stationary-spin-bike.jpg")
        self.assertContains(response, "images/exercises/stairmaster-step-mill.jpg")
        self.assertContains(response, "images/exercises/rowing-machine.jpg")
        self.assertContains(response, "images/exercises/jump-rope.jpg")
        self.assertNotContains(response, 'class="variation-media-placeholder"')

        img_pos = html.index("images/exercises/flat-dumbbell-press.jpg")
        name_pos = html.index(">Flat Dumbbell Press</h3>")
        self.assertLess(img_pos, name_pos)

    def test_selecting_rest_day_keeps_all_variations_disabled(self):
        self.client.force_login(self.user)
        # 2026-12-20 is a Sunday (configured as Rest Day).
        response = self.client.get(f"{self.url}?date=2026-12-20")

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["date_info"]["is_rest_only"])
        self.assertNotContains(response, "variation-category is-enabled")

    def test_edit_workout_this_day_only_creates_override_without_changing_weekly_split(self):
        self.client.force_login(self.user)
        response = self.client.post(
            self.url,
            {
                "action": "edit_date_workout",
                "selected_date": "2026-12-14",
                "scope": "this_day",
                "splits": ["legs"],
            },
            follow=True,
        )

        self.assertEqual(response.status_code, 200)
        override = WorkoutDateOverride.objects.get(
            user=self.user,
            date=date(2026, 12, 14),
        )
        self.assertEqual(override.selected_splits, ["legs"])

        weekly_monday = WorkoutSplit.objects.get(user=self.user, day_of_week=0)
        self.assertEqual(weekly_monday.selected_splits, ["chest", "biceps"])

        sections = {
            sec["category_key"]: sec["is_enabled"]
            for sec in response.context["variation_sections"]
        }
        self.assertTrue(sections["legs"])
        self.assertFalse(sections["chest"])
        self.assertContains(response, "Changed for this day only")

        # Next Monday (2026-12-21) still follows the original weekly split.
        next_monday = self.client.get(f"{self.url}?date=2026-12-21")
        next_sections = {
            sec["category_key"]: sec["is_enabled"]
            for sec in next_monday.context["variation_sections"]
        }
        self.assertTrue(next_sections["chest"])
        self.assertFalse(next_sections["legs"])

    def test_edit_workout_entire_split_updates_weekly_plan_and_clears_override(self):
        self.client.force_login(self.user)
        WorkoutDateOverride.objects.create(
            user=self.user,
            date=date(2026, 12, 14),
            selected_splits=["legs"],
        )

        response = self.client.post(
            self.url,
            {
                "action": "edit_date_workout",
                "selected_date": "2026-12-14",
                "scope": "entire_split",
                "splits": ["back", "triceps"],
            },
            follow=True,
        )

        self.assertEqual(response.status_code, 200)
        self.assertFalse(
            WorkoutDateOverride.objects.filter(
                user=self.user,
                date=date(2026, 12, 14),
            ).exists()
        )
        weekly_monday = WorkoutSplit.objects.get(user=self.user, day_of_week=0)
        self.assertEqual(weekly_monday.selected_splits, ["back", "triceps"])

        sections = {
            sec["category_key"]: sec["is_enabled"]
            for sec in response.context["variation_sections"]
        }
        self.assertTrue(sections["back"])
        self.assertTrue(sections["triceps"])
        self.assertFalse(sections["chest"])


class WorkoutLoggingAndHistoryTests(TestCase):
    """Verify per-set weight/reps logging and the Workout History page."""

    def setUp(self):
        self.user = User.objects.create_user(
            username="set_logger",
            email="logger@example.com",
            password="StrongGymPassword!99",
        )
        self.other_user = User.objects.create_user(
            username="other_logger",
            email="other@example.com",
            password="StrongGymPassword!99",
        )
        self.track_url = reverse("workouts:workout_tracking")
        self.history_url = reverse("workouts:workout_history")

        WorkoutPlanPreference.objects.create(user=self.user, setup_completed=True)
        WorkoutSplit.objects.create(
            user=self.user,
            day_of_week=0,  # Monday
            selected_splits=["chest", "biceps"],
        )

    def test_log_exercise_saves_individual_sets_and_shows_on_history(self):
        self.client.force_login(self.user)
        # 2026-12-07 is a Monday (Chest & Biceps).
        response = self.client.post(
            self.track_url,
            {
                "action": "log_exercise",
                "selected_date": "2026-12-07",
                "category_key": "chest",
                "variation_name": "Incline Dumbbell Press",
                "set_weight": ["20", "25", "30"],
                "set_reps": ["14", "13", "10"],
            },
            follow=True,
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Saved Incline Dumbbell Press (3 sets)!")
        self.assertContains(response, "3 sets logged")

        log_entry = WorkoutLog.objects.get(
            user=self.user,
            date=date(2026, 12, 7),
            variation_name="Incline Dumbbell Press",
        )
        sets = list(log_entry.sets.order_by("set_number"))
        self.assertEqual(len(sets), 3)
        self.assertEqual(sets[0].weight_kg, Decimal("20"))
        self.assertEqual(sets[0].reps, 14)
        self.assertEqual(sets[1].weight_kg, Decimal("25"))
        self.assertEqual(sets[1].reps, 13)
        self.assertEqual(sets[2].weight_kg, Decimal("30"))
        self.assertEqual(sets[2].reps, 10)

        history = self.client.get(self.history_url)
        self.assertEqual(history.status_code, 200)
        self.assertContains(history, "Workout History")
        self.assertContains(history, "Incline Dumbbell Press")
        self.assertContains(history, "20 kg &times; 14 reps")
        self.assertContains(history, "25 kg &times; 13 reps")
        self.assertContains(history, "30 kg &times; 10 reps")
        self.assertContains(history, "905 kg")

    def test_updating_logged_variation_replaces_sets_cleanly(self):
        self.client.force_login(self.user)
        self.client.post(
            self.track_url,
            {
                "action": "log_exercise",
                "selected_date": "2026-12-07",
                "category_key": "chest",
                "variation_name": "Flat Barbell Bench Press",
                "set_weight": ["40", "50", "60"],
                "set_reps": ["12", "10", "8"],
            },
        )
        self.client.post(
            self.track_url,
            {
                "action": "log_exercise",
                "selected_date": "2026-12-07",
                "category_key": "chest",
                "variation_name": "Flat Barbell Bench Press",
                "set_weight": ["50", "60"],
                "set_reps": ["10", "8"],
            },
        )

        self.assertEqual(WorkoutLog.objects.filter(user=self.user).count(), 1)
        sets = list(
            WorkoutSet.objects.filter(
                workout_log__user=self.user
            ).order_by("set_number")
        )
        self.assertEqual(len(sets), 2)
        self.assertEqual(sets[0].weight_kg, Decimal("50"))
        self.assertEqual(sets[1].weight_kg, Decimal("60"))

    def test_cannot_log_variation_from_disabled_category(self):
        self.client.force_login(self.user)
        # Monday is Chest & Biceps; Legs should be rejected.
        response = self.client.post(
            self.track_url,
            {
                "action": "log_exercise",
                "selected_date": "2026-12-07",
                "category_key": "legs",
                "variation_name": "Barbell Back Squat",
                "set_weight": ["60"],
                "set_reps": ["10"],
            },
            follow=True,
        )

        self.assertEqual(response.status_code, 200)
        self.assertFalse(WorkoutLog.objects.filter(user=self.user).exists())
        self.assertContains(response, "disabled for the selected date")

    def test_invalid_set_values_are_rejected(self):
        self.client.force_login(self.user)
        response = self.client.post(
            self.track_url,
            {
                "action": "log_exercise",
                "selected_date": "2026-12-07",
                "category_key": "chest",
                "variation_name": "Incline Dumbbell Press",
                "set_weight": ["-5"],
                "set_reps": ["10"],
            },
            follow=True,
        )

        self.assertEqual(response.status_code, 200)
        self.assertFalse(WorkoutLog.objects.filter(user=self.user).exists())
        self.assertContains(response, "weight must be between 0 and 2000 kg")

    def test_history_filtering_and_user_scoped_delete(self):
        chest_log = WorkoutLog.objects.create(
            user=self.user,
            date=date(2026, 12, 7),
            category_key="chest",
            variation_name="Flat Dumbbell Press",
        )
        WorkoutSet.objects.create(
            workout_log=chest_log,
            set_number=1,
            weight_kg=Decimal("22.5"),
            reps=12,
        )
        biceps_log = WorkoutLog.objects.create(
            user=self.user,
            date=date(2026, 12, 7),
            category_key="biceps",
            variation_name="Dumbbell Hammer Curl",
        )
        WorkoutSet.objects.create(
            workout_log=biceps_log,
            set_number=1,
            weight_kg=Decimal("15"),
            reps=12,
        )
        other_log = WorkoutLog.objects.create(
            user=self.other_user,
            date=date(2026, 12, 7),
            category_key="chest",
            variation_name="Flat Barbell Bench Press",
        )

        self.client.force_login(self.user)
        filtered = self.client.get(f"{self.history_url}?category=biceps")
        self.assertContains(filtered, "Dumbbell Hammer Curl")
        self.assertNotContains(filtered, "Flat Dumbbell Press")

        # Attempting to delete another user's log does nothing.
        self.client.post(
            self.history_url,
            {"action": "delete_log", "log_id": str(other_log.pk)},
        )
        self.assertTrue(WorkoutLog.objects.filter(pk=other_log.pk).exists())

        # Deleting own log removes it cleanly.
        self.client.post(
            self.history_url,
            {"action": "delete_log", "log_id": str(biceps_log.pk)},
        )
        self.assertFalse(WorkoutLog.objects.filter(pk=biceps_log.pk).exists())

    def test_mark_date_as_skipped_disables_variations_and_shows_in_history(self):
        self.client.force_login(self.user)
        response = self.client.post(
            self.track_url,
            {
                "action": "edit_date_workout",
                "selected_date": "2026-12-07",
                "scope": "skipped",
                "custom_note": "Busy at work",
            },
            follow=True,
        )

        self.assertEqual(response.status_code, 200)
        override = WorkoutDateOverride.objects.get(
            user=self.user,
            date=date(2026, 12, 7),
        )
        self.assertEqual(override.selected_splits, ["skipped"])
        self.assertEqual(override.custom_note, "Busy at work")
        self.assertTrue(response.context["date_info"]["is_skipped"])
        self.assertNotContains(response, "variation-category is-enabled")

        # Weekly Monday split remains untouched for other Mondays.
        next_monday = self.client.get(f"{self.track_url}?date=2026-12-14")
        next_sections = {
            sec["category_key"]: sec["is_enabled"]
            for sec in next_monday.context["variation_sections"]
        }
        self.assertTrue(next_sections["chest"])

        # Cannot log sets on a skipped date.
        blocked_log = self.client.post(
            self.track_url,
            {
                "action": "log_exercise",
                "selected_date": "2026-12-07",
                "category_key": "chest",
                "variation_name": "Incline Dumbbell Press",
                "set_weight": ["20"],
                "set_reps": ["12"],
            },
            follow=True,
        )
        self.assertFalse(WorkoutLog.objects.filter(user=self.user).exists())
        self.assertContains(blocked_log, "disabled for the selected date")

        # Workout History displays the skipped day cleanly and filters by skipped.
        history = self.client.get(f"{self.history_url}?category=skipped")
        self.assertEqual(history.status_code, 200)
        self.assertContains(history, "Skipped")
        self.assertContains(history, "Busy at work")
        self.assertEqual(history.context["total_days"], 0)
        self.assertEqual(history.context["total_exercises"], 0)

        # User can clear the skipped status from history.
        self.client.post(
            self.history_url,
            {"action": "delete_skip", "override_id": str(override.pk)},
        )
        self.assertFalse(WorkoutDateOverride.objects.filter(pk=override.pk).exists())

    def test_cardio_logs_minutes_without_sets_or_weight(self):
        WorkoutSplit.objects.create(
            user=self.user,
            day_of_week=1,  # Tuesday
            selected_splits=["cardio", "core"],
        )
        self.client.force_login(self.user)

        # Invalid duration is rejected cleanly.
        invalid = self.client.post(
            self.track_url,
            {
                "action": "log_exercise",
                "selected_date": "2026-12-08",
                "category_key": "cardio",
                "variation_name": "Incline Treadmill Walk",
                "duration_minutes": "0",
            },
            follow=True,
        )
        self.assertEqual(invalid.status_code, 200)
        self.assertFalse(WorkoutLog.objects.filter(user=self.user).exists())
        self.assertContains(invalid, "between 1 and 600 minutes")

        # Valid duration logs minutes with zero WorkoutSet rows.
        response = self.client.post(
            self.track_url,
            {
                "action": "log_exercise",
                "selected_date": "2026-12-08",
                "category_key": "cardio",
                "variation_name": "Incline Treadmill Walk",
                "duration_minutes": "35",
            },
            follow=True,
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Saved Incline Treadmill Walk (35 min)!")
        self.assertContains(response, "35 min logged")
        self.assertContains(response, 'data-tracking-mode="cardio"')

        log_entry = WorkoutLog.objects.get(
            user=self.user,
            date=date(2026, 12, 8),
            variation_name="Incline Treadmill Walk",
        )
        self.assertEqual(log_entry.duration_minutes, 35)
        self.assertEqual(log_entry.sets.count(), 0)

        history = self.client.get(self.history_url)
        self.assertEqual(history.status_code, 200)
        self.assertContains(history, "35 min cardio")
        self.assertContains(history, "Cardio Time")
        self.assertContains(history, "Duration")
        self.assertNotContains(history, "0 kg &times;")
        self.assertEqual(history.context["total_sets"], 0)
        self.assertEqual(history.context["total_cardio_minutes"], 35)

    def test_bodyweight_and_optional_weight_abs_logging(self):
        WorkoutSplit.objects.create(
            user=self.user,
            day_of_week=1,  # Tuesday
            selected_splits=["core", "cardio"],
        )
        self.client.force_login(self.user)

        # Pure bodyweight Abs exercise accepts reps-only without set_weight fields.
        resp_bw = self.client.post(
            self.track_url,
            {
                "action": "log_exercise",
                "selected_date": "2026-12-08",
                "category_key": "core",
                "variation_name": "Hanging Leg Raises",
                "set_reps": ["15", "12", "10"],
            },
            follow=True,
        )
        self.assertEqual(resp_bw.status_code, 200)
        self.assertContains(resp_bw, "Saved Hanging Leg Raises (3 sets)!")
        bw_log = WorkoutLog.objects.get(
            user=self.user,
            date=date(2026, 12, 8),
            variation_name="Hanging Leg Raises",
        )
        bw_sets = list(bw_log.sets.order_by("set_number"))
        self.assertEqual([(s.weight_kg, s.reps) for s in bw_sets], [
            (Decimal("0"), 15),
            (Decimal("0"), 12),
            (Decimal("0"), 10),
        ])

        # Hybrid Abs exercise can also toggle optional added weight on when desired.
        resp_weighted = self.client.post(
            self.track_url,
            {
                "action": "log_exercise",
                "selected_date": "2026-12-08",
                "category_key": "core",
                "variation_name": "Russian Twists",
                "weight_mode": "weighted",
                "set_weight": ["10", "10"],
                "set_reps": ["20", "20"],
            },
            follow=True,
        )
        self.assertEqual(resp_weighted.status_code, 200)
        self.assertContains(resp_weighted, "Saved Russian Twists (2 sets)!")

        history = self.client.get(self.history_url)
        self.assertEqual(history.status_code, 200)
        self.assertContains(history, "Bodyweight (37 reps)")
        self.assertContains(history, "15 reps")
        self.assertContains(history, "10 kg &times; 20 reps")
        self.assertNotContains(history, "0 kg &times; 15 reps")

    def test_workout_history_paginates_five_days_per_page_with_cumulative_count(self):
        from datetime import timedelta

        start = date(2026, 11, 1)
        for offset in range(12):
            log = WorkoutLog.objects.create(
                user=self.user,
                date=start + timedelta(days=offset),
                category_key="chest",
                variation_name="Flat Dumbbell Press",
            )
            WorkoutSet.objects.create(
                workout_log=log,
                set_number=1,
                weight_kg=Decimal("20"),
                reps=10,
            )

        self.client.force_login(self.user)

        page1 = self.client.get(self.history_url)
        self.assertEqual(page1.status_code, 200)
        self.assertEqual(len(page1.context["history_days"]), 5)
        self.assertEqual(page1.context["total_days"], 12)
        self.assertContains(page1, "Showing <strong>5</strong> of <strong>12</strong>")
        self.assertContains(page1, "Page 1 of 3")

        page2 = self.client.get(f"{self.history_url}?page=2&category=chest")
        self.assertEqual(page2.status_code, 200)
        self.assertEqual(len(page2.context["history_days"]), 5)
        self.assertContains(page2, "Showing <strong>10</strong> of <strong>12</strong>")
        self.assertContains(page2, "category=chest&amp;page=3")

        page3 = self.client.get(f"{self.history_url}?page=3")
        self.assertEqual(page3.status_code, 200)
        self.assertEqual(len(page3.context["history_days"]), 2)
        self.assertContains(page3, "Showing <strong>12</strong> of <strong>12</strong>")
