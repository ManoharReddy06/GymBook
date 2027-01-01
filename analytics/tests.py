"""Tests for the Analytics dashboard, sidebar placement, and +/- collapsible sections."""

import json
import re
from datetime import date, timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from nutrition.models import FoodLog, NutritionGoalPreference
from progress.models import ProgressEntry, ProgressPlanPreference
from workouts.models import (
    WorkoutDateOverride,
    WorkoutLog,
    WorkoutPlanPreference,
    WorkoutSet,
    WorkoutSplit,
)

User = get_user_model()


class AnalyticsAndCollapsibleTests(TestCase):
    """Verify workout/progress aggregations, chart payloads, sidebar order, and collapse defaults."""

    def setUp(self):
        self.user = User.objects.create_user(
            username="analytics_athlete",
            email="analytics@example.com",
            password="StrongGymPassword!99",
        )
        self.other_user = User.objects.create_user(
            username="other_analytics_athlete",
            email="otheranalytics@example.com",
            password="StrongGymPassword!99",
        )
        self.url = reverse("analytics:dashboard")

        ProgressPlanPreference.objects.create(
            user=self.user,
            goal_type=ProgressPlanPreference.GOAL_BULK,
            starting_weight_kg=Decimal("63"),
            target_weight_kg=Decimal("65"),
            height_cm=Decimal("178"),
            frequency=ProgressPlanPreference.FREQUENCY_WEEKLY,
            weekly_day=5,
            setup_completed=True,
        )

    def test_sidebar_places_analytics_directly_below_dashboard(self):
        self.client.force_login(self.user)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        html = response.content.decode("utf-8")

        sidebar = html[html.index('aria-label="Dashboard navigation"') : html.index("</aside>")]
        dash_pos = sidebar.index('<span class="sidebar-label">Dashboard</span>')
        analytics_pos = sidebar.index('<span class="sidebar-label">Analytics</span>')
        workout_pos = sidebar.index('<span class="sidebar-label">Workout Tracking</span>')
        progress_pos = sidebar.index('<span class="sidebar-label">Progress Tracking</span>')
        water_pos = sidebar.index('<span class="sidebar-label">Water Tracker</span>')
        self.assertLess(dash_pos, analytics_pos)
        self.assertLess(analytics_pos, workout_pos)
        self.assertLess(progress_pos, water_pos)

    def test_analytics_aggregates_workouts_variations_push_pull_and_progress(self):
        today = timezone.localdate()
        d1 = today - timedelta(days=10)
        d2 = today - timedelta(days=3)
        old_day = today - timedelta(days=120)

        # Day 1 & Day 2: Chest (push) + Back (pull) + Legs
        log1 = WorkoutLog.objects.create(
            user=self.user,
            date=d1,
            category_key="chest",
            variation_name="Incline Dumbbell Press",
        )
        WorkoutSet.objects.create(workout_log=log1, set_number=1, weight_kg=Decimal("20"), reps=12)
        WorkoutSet.objects.create(workout_log=log1, set_number=2, weight_kg=Decimal("25"), reps=10)

        log2 = WorkoutLog.objects.create(
            user=self.user,
            date=d2,
            category_key="chest",
            variation_name="Incline Dumbbell Press",
        )
        WorkoutSet.objects.create(workout_log=log2, set_number=1, weight_kg=Decimal("30"), reps=10)

        pull_log = WorkoutLog.objects.create(
            user=self.user,
            date=d2,
            category_key="back",
            variation_name="Pull-Ups",
        )
        WorkoutSet.objects.create(workout_log=pull_log, set_number=1, weight_kg=Decimal("70"), reps=8)

        old_log = WorkoutLog.objects.create(
            user=self.user,
            date=old_day,
            category_key="legs",
            variation_name="Barbell Back Squat",
        )
        WorkoutSet.objects.create(workout_log=old_log, set_number=1, weight_kg=Decimal("90"), reps=5)

        WorkoutDateOverride.objects.create(
            user=self.user,
            date=today - timedelta(days=1),
            selected_splits=["skipped"],
        )

        # Another user's data must not appear
        other_log = WorkoutLog.objects.create(
            user=self.other_user,
            date=d2,
            category_key="chest",
            variation_name="Secret Exercise",
        )
        WorkoutSet.objects.create(workout_log=other_log, set_number=1, weight_kg=Decimal("150"), reps=10)

        # Progress body entries
        ProgressEntry.objects.create(
            user=self.user,
            date=d1,
            weight_kg=Decimal("63.5"),
            chest_size=Decimal("40"),
            biceps_size=Decimal("14.5"),
        )
        ProgressEntry.objects.create(
            user=self.user,
            date=d2,
            weight_kg=Decimal("64.5"),
            chest_size=Decimal("41.2"),
            biceps_size=Decimal("15"),
        )

        self.client.force_login(self.user)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        html = response.content.decode("utf-8")

        self.assertIn("analytics-weight-chart", html)
        self.assertIn("analytics-measurements-chart", html)
        self.assertIn("analytics-day-chart", html)
        self.assertIn("analytics-split-chart", html)
        self.assertIn("analytics-variation-chart", html)
        self.assertIn("Incline Dumbbell Press", html)
        self.assertIn("+5 kg (+20%)", html)
        self.assertNotIn("Secret Exercise", html)
        self.assertIn("+1 kg", html)
        self.assertIn("+1.2 in", html)

        # Verify chart JSON payload structure safely embedded via json_script
        match = re.search(
            r'<script id="analytics-chart-data" type="application/json">(.*?)</script>',
            html,
            re.DOTALL,
        )
        self.assertIsNotNone(match)
        payload = json.loads(match.group(1))
        self.assertEqual(payload["target_weight"], 65.0)
        self.assertEqual(len(payload["weight_series"]), 2)
        movement_keys = {item["key"] for item in payload["movement_breakdown"]}
        self.assertEqual(movement_keys, {"push", "pull", "legs"})

        # Last 30 days filter excludes the 120-day-old Squat session cleanly
        filtered = self.client.get(f"{self.url}?range=30")
        self.assertNotContains(filtered, "Barbell Back Squat")
        self.assertContains(filtered, "Incline Dumbbell Press")

    def test_analytics_tracks_cardio_minutes_and_bodyweight_reps(self):
        today = timezone.localdate()
        d1 = today - timedelta(days=5)
        d2 = today - timedelta(days=1)

        WorkoutLog.objects.create(
            user=self.user,
            date=d1,
            category_key="cardio",
            variation_name="Incline Treadmill Walk",
            duration_minutes=25,
        )
        WorkoutLog.objects.create(
            user=self.user,
            date=d2,
            category_key="cardio",
            variation_name="Incline Treadmill Walk",
            duration_minutes=40,
        )

        abs_log1 = WorkoutLog.objects.create(
            user=self.user,
            date=d1,
            category_key="core",
            variation_name="Hanging Leg Raises",
        )
        WorkoutSet.objects.create(workout_log=abs_log1, set_number=1, weight_kg=Decimal("0"), reps=15)
        WorkoutSet.objects.create(workout_log=abs_log1, set_number=2, weight_kg=Decimal("0"), reps=15)

        abs_log2 = WorkoutLog.objects.create(
            user=self.user,
            date=d2,
            category_key="core",
            variation_name="Hanging Leg Raises",
        )
        WorkoutSet.objects.create(workout_log=abs_log2, set_number=1, weight_kg=Decimal("0"), reps=25)
        WorkoutSet.objects.create(workout_log=abs_log2, set_number=2, weight_kg=Decimal("0"), reps=20)

        self.client.force_login(self.user)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        html = response.content.decode("utf-8")

        self.assertIn("65 min", html)
        self.assertIn("+15 min (+60%)", html)
        self.assertIn("+15 reps (+50%)", html)
        self.assertEqual(response.context["workout_data"]["peak_lift_label"], "--")

        match = re.search(
            r'<script id="analytics-chart-data" type="application/json">(.*?)</script>',
            html,
            re.DOTALL,
        )
        self.assertIsNotNone(match)
        payload = json.loads(match.group(1))
        self.assertEqual(
            [p["duration_minutes"] for p in payload["variation_series_map"]["cardio::Incline Treadmill Walk"]],
            [25, 40],
        )
        self.assertEqual(
            [p["reps"] for p in payload["variation_series_map"]["core::Hanging Leg Raises"]],
            [30, 45],
        )

    def test_additional_sections_default_collapsed_with_plus_minus_toggles(self):
        WorkoutPlanPreference.objects.create(user=self.user, setup_completed=True)
        WorkoutSplit.objects.create(user=self.user, day_of_week=0, selected_splits=["chest"])

        self.client.force_login(self.user)
        progress_resp = self.client.get(reverse("accounts:progress_tracking"))
        progress_html = progress_resp.content.decode("utf-8")
        # Additional Body Measurements & Check-In Note start collapsed (+) with hidden body
        self.assertRegex(
            progress_html,
            r'(?s)Additional Body Measurements \(Optional\).*?aria-expanded="false".*?data-collapse-body hidden',
        )
        self.assertRegex(
            progress_html,
            r'(?s)Additional Check-In Note \(Optional\).*?aria-expanded="false".*?data-collapse-body hidden',
        )

        # Enabled Chest split starts expanded; disabled Back starts collapsed
        workout_resp = self.client.get(
            f"{reverse('workouts:workout_tracking')}?date=2026-12-14"
        )
        workout_html = workout_resp.content.decode("utf-8")
        self.assertRegex(
            workout_html,
            r'(?s)data-category-key="chest".*?aria-expanded="true".*?class="variations-grid collapsible-body" data-collapse-body\s*>',
        )
        self.assertRegex(
            workout_html,
            r'(?s)data-category-key="back".*?aria-expanded="false".*?data-collapse-body hidden',
        )

    def test_monthly_pie_chart_classifies_skipped_rest_categories_and_variations(self):
        # Completed month: November 2026 (30 days)
        WorkoutDateOverride.objects.create(
            user=self.user, date=date(2026, 11, 2), selected_splits=["skipped"]
        )
        WorkoutDateOverride.objects.create(
            user=self.user, date=date(2026, 11, 9), selected_splits=["skipped"]
        )

        # Day with 2 Chest + 1 Biceps variation => Chest gets 2/3 day, Biceps gets 1/3 day.
        for cat, var in [
            ("chest", "Flat Dumbbell Press"),
            ("chest", "Incline Dumbbell Press"),
            ("biceps", "Barbell Bicep Curl"),
        ]:
            log = WorkoutLog.objects.create(
                user=self.user, date=date(2026, 11, 4), category_key=cat, variation_name=var
            )
            WorkoutSet.objects.create(workout_log=log, set_number=1, weight_kg=Decimal("20"), reps=10)

        # Legs day + Back day + Cardio day
        legs_log = WorkoutLog.objects.create(
            user=self.user, date=date(2026, 11, 6), category_key="legs", variation_name="Leg Press"
        )
        WorkoutSet.objects.create(workout_log=legs_log, set_number=1, weight_kg=Decimal("100"), reps=12)

        back_log = WorkoutLog.objects.create(
            user=self.user, date=date(2026, 11, 11), category_key="back", variation_name="Pull-Ups"
        )
        WorkoutSet.objects.create(workout_log=back_log, set_number=1, weight_kg=Decimal("0"), reps=10)

        WorkoutLog.objects.create(
            user=self.user,
            date=date(2026, 11, 13),
            category_key="cardio",
            variation_name="Incline Treadmill Walk",
            duration_minutes=20,
        )

        self.client.force_login(self.user)
        resp = self.client.get(f"{self.url}?month=2026-11")
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "analytics-monthly-pie-chart")
        self.assertContains(resp, "Activity &amp; Workout Breakdown (%)")
        self.assertContains(resp, "pie-slice-dates-modal")

        pie = resp.context["monthly_pie"]
        self.assertEqual(pie["eval_days"], 30)
        self.assertEqual(pie["skipped_days"], 2)
        self.assertEqual(pie["workout_days"], 4)
        self.assertEqual(pie["rest_days"], 24)
        self.assertEqual(pie["skipped_pct"], 6.7)
        self.assertEqual(pie["rest_pct"], 80.0)
        self.assertEqual(pie["total_variations_logged"], 6)

        cat_by_key = {s["key"]: s for s in pie["category_slices"]}
        for expected in ("chest", "biceps", "legs", "back", "cardio", "rest", "skipped"):
            self.assertIn(expected, cat_by_key)
        self.assertAlmostEqual(sum(s["pct"] for s in cat_by_key.values()), 100.0, delta=0.3)

        # Clicking a slice has exact dates attached for the popup modal.
        self.assertEqual(
            [d["date_iso"] for d in cat_by_key["skipped"]["dates"]],
            ["2026-11-09", "2026-11-02"],
        )
        self.assertEqual(
            [d["date_iso"] for d in cat_by_key["legs"]["dates"]],
            ["2026-11-06"],
        )
        self.assertEqual(cat_by_key["legs"]["dates"][0]["detail"], "Leg Press")

        var_labels = [s["label"] for s in pie["variation_slices"]]
        self.assertIn("Flat Dumbbell Press (Chest)", var_labels)
        self.assertIn("Incline Treadmill Walk (Cardio)", var_labels)
        self.assertIn("Rest Days", var_labels)
        self.assertIn("Skipped Days", var_labels)

        # Flexible period criteria: last_30, custom range, and year.
        custom_resp = self.client.get(
            f"{self.url}?pie_period=custom&pie_start=2026-11-01&pie_end=2026-11-15"
        )
        self.assertEqual(custom_resp.context["monthly_pie"]["eval_days"], 15)
        self.assertEqual(custom_resp.context["monthly_pie"]["skipped_days"], 2)

        last30_resp = self.client.get(f"{self.url}?pie_period=last_30")
        self.assertEqual(last30_resp.context["monthly_pie"]["eval_days"], 30)

        year_resp = self.client.get(f"{self.url}?pie_period=year&pie_year=2025")
        self.assertEqual(year_resp.context["monthly_pie"]["eval_days"], 365)

    def test_consistency_weekly_monthly_yearly_for_gym_calories_and_protein(self):
        NutritionGoalPreference.objects.create(
            user=self.user,
            daily_calories_goal=2000,
            daily_protein_goal_g=100,
        )
        today = timezone.localdate()

        # Weekly (last 7 days): 4 days hit protein (>=100g), 2 days hit calories (>=2000 kcal), 1 day skipped.
        for offset, kcal, prot in [
            (0, 2100, 120),
            (1, 2200, 110),
            (2, 1600, 105),
            (3, 1500, 100),
            (4, 1400, 70),
        ]:
            FoodLog.objects.create(
                user=self.user,
                date=today - timedelta(days=offset),
                meal_slot="lunch",
                food_key="chicken_breast_cooked",
                food_name="Chicken Breast (Cooked)",
                category="protein_meat",
                quantity=Decimal("200"),
                unit="g",
                calories=Decimal(kcal),
                protein_g=Decimal(prot),
            )
        WorkoutDateOverride.objects.create(
            user=self.user,
            date=today - timedelta(days=2),
            selected_splits=["skipped"],
        )

        # Monthly exact 30-day check using November 2026: 3 skipped days => 27 / 30 = 90.0% consistent.
        for day_num in (2, 10, 20):
            WorkoutDateOverride.objects.create(
                user=self.user,
                date=date(2026, 11, day_num),
                selected_splits=["skipped"],
            )
        # Other user skipped day must NOT affect self.user's consistency.
        WorkoutDateOverride.objects.create(
            user=self.other_user,
            date=date(2026, 11, 25),
            selected_splits=["skipped"],
        )

        self.client.force_login(self.user)
        resp = self.client.get(f"{self.url}?consistency_month=2026-11")
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Consistency Overview: Gym, Calories &amp; Protein (%)")
        self.assertContains(resp, "consistency-gym-chart")
        self.assertContains(resp, "consistency-calories-chart")
        self.assertContains(resp, "consistency-protein-chart")
        self.assertContains(resp, 'data-consistency-period="weekly"')
        self.assertContains(resp, 'data-consistency-period="monthly"')
        self.assertContains(resp, 'data-consistency-period="yearly"')

        cons = resp.context["consistency_data"]
        # Weekly: 7 days, 1 skipped => 6/7 = 85.7%, 4/7 protein => 57.1%, 2/7 calories => 28.6%.
        self.assertEqual(cons["weekly"]["eval_days"], 7)
        self.assertEqual(cons["weekly"]["gym"]["pct"], 85.7)
        self.assertEqual(cons["weekly"]["protein"]["completed_days"], 4)
        self.assertEqual(cons["weekly"]["protein"]["pct"], 57.1)
        self.assertEqual(cons["weekly"]["calories"]["completed_days"], 2)
        self.assertEqual(cons["weekly"]["calories"]["pct"], 28.6)

        # Monthly (Nov 2026, 30 days): 3 skipped => 90.0% consistent.
        self.assertEqual(cons["monthly"]["eval_days"], 30)
        self.assertEqual(cons["monthly"]["gym"]["skipped_days"], 3)
        self.assertEqual(cons["monthly"]["gym"]["consistent_days"], 27)
        self.assertEqual(cons["monthly"]["gym"]["pct"], 90.0)

        # Yearly spans Jan 1 of current year through today.
        expected_year_days = (today - date(today.year, 1, 1)).days + 1
        self.assertEqual(cons["yearly"]["eval_days"], expected_year_days)
