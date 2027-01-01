"""Tests for unified history date filters and filtered PDF exports across all 4 trackers."""

from datetime import date, timedelta
from decimal import Decimal
import io

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from pypdf import PdfReader

from nutrition.models import FoodLog
from progress.models import ProgressEntry, ProgressPlanPreference
from water.models import WaterLog
from workouts.models import WorkoutLog, WorkoutSet

User = get_user_model()


def _extract_pdf_text(content: bytes) -> str:
    reader = PdfReader(io.BytesIO(content))
    return "\n".join(page.extract_text() or "" for page in reader.pages)


class HistoryFilterAndPdfExportTests(TestCase):
    """Verify date-range filters and PDF exports reflect profile name and active filters."""

    def setUp(self):
        self.user = User.objects.create_user(
            username="manohar_test",
            first_name="Manohar",
            last_name="Reddy",
            email="manohar@example.com",
            password="StrongGymPassword!99",
        )
        self.client.force_login(self.user)
        self.today = timezone.localdate()
        self.in_month_date = date(2026, 12, 10)
        self.other_month_date = date(2026, 11, 5)
        self.last_year_date = date(2025, 6, 15)

        # Workout logs (3 dates, 2 categories)
        w1 = WorkoutLog.objects.create(
            user=self.user,
            date=self.in_month_date,
            category_key="chest",
            variation_name="Flat Barbell Bench Press",
        )
        WorkoutSet.objects.create(workout_log=w1, set_number=1, weight_kg=Decimal("60"), reps=10)

        w2 = WorkoutLog.objects.create(
            user=self.user,
            date=self.other_month_date,
            category_key="back",
            variation_name="Wide-Grip Lat Pulldown",
        )
        WorkoutSet.objects.create(workout_log=w2, set_number=1, weight_kg=Decimal("50"), reps=12)

        w3 = WorkoutLog.objects.create(
            user=self.user,
            date=self.last_year_date,
            category_key="legs",
            variation_name="Barbell Back Squat",
        )
        WorkoutSet.objects.create(workout_log=w3, set_number=1, weight_kg=Decimal("80"), reps=8)

        # Water logs
        WaterLog.objects.create(
            user=self.user,
            date=self.in_month_date,
            amount_ml=1000,
            container_key="1000ml",
            container_label="1 L Bottle",
        )
        WaterLog.objects.create(
            user=self.user,
            date=self.other_month_date,
            amount_ml=750,
            container_key="750ml",
            container_label="750 ml Bottle",
        )
        WaterLog.objects.create(
            user=self.user,
            date=self.today,
            amount_ml=500,
            container_key="500ml",
            container_label="500 ml Bottle",
        )

        # Diet logs
        FoodLog.objects.create(
            user=self.user,
            date=self.in_month_date,
            meal_slot="breakfast",
            food_key="oats",
            food_name="Protein Oats December",
            category="grains_breakfast",
            quantity=Decimal("100"),
            unit="g",
            calories=Decimal("380"),
            protein_g=Decimal("22"),
            carbs_g=Decimal("55"),
            fat_g=Decimal("7"),
        )
        FoodLog.objects.create(
            user=self.user,
            date=self.other_month_date,
            meal_slot="lunch",
            food_key="chicken",
            food_name="Chicken Curry November",
            category="protein",
            quantity=Decimal("200"),
            unit="g",
            calories=Decimal("420"),
            protein_g=Decimal("45"),
            carbs_g=Decimal("10"),
            fat_g=Decimal("18"),
        )

        # Progress plan & entries
        ProgressPlanPreference.objects.create(
            user=self.user,
            goal_type=ProgressPlanPreference.GOAL_BULK,
            starting_weight_kg=Decimal("63"),
            target_weight_kg=Decimal("70"),
            height_cm=Decimal("175"),
            frequency=ProgressPlanPreference.FREQUENCY_WEEKLY,
            weekly_day=5,
            setup_completed=True,
        )
        ProgressEntry.objects.create(
            user=self.user,
            date=self.in_month_date,
            weight_kg=Decimal("65.5"),
            height_cm=Decimal("175"),
            notes="Dec progress note",
        )
        ProgressEntry.objects.create(
            user=self.user,
            date=self.other_month_date,
            weight_kg=Decimal("64.0"),
            height_cm=Decimal("175"),
            notes="Nov progress note",
        )

    def test_workout_history_filters_and_filtered_pdf(self):
        # Month filter on HTML view
        resp = self.client.get(reverse("workouts:workout_history"), {"period": "month", "month": "2026-12"})
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Flat Barbell Bench Press")
        self.assertNotContains(resp, "Wide-Grip Lat Pulldown")
        self.assertNotContains(resp, "Barbell Back Squat")
        self.assertContains(resp, "Export PDF")

        # Year filter
        yr_resp = self.client.get(reverse("workouts:workout_history"), {"period": "year", "year": "2025"})
        self.assertEqual(yr_resp.status_code, 200)
        self.assertContains(yr_resp, "Barbell Back Squat")
        self.assertNotContains(yr_resp, "Flat Barbell Bench Press")

        # Custom range filter
        rng_resp = self.client.get(
            reverse("workouts:workout_history"),
            {"period": "range", "date_from": "2026-11-01", "date_to": "2026-11-30"},
        )
        self.assertContains(rng_resp, "Wide-Grip Lat Pulldown")
        self.assertNotContains(rng_resp, "Flat Barbell Bench Press")

        # Filtered PDF export includes only December 2026 chest workout + profile name
        pdf_resp = self.client.get(
            reverse("workouts:export_workout_history_pdf"),
            {"category": "chest", "period": "month", "month": "2026-12"},
        )
        self.assertEqual(pdf_resp.status_code, 200)
        self.assertEqual(pdf_resp["Content-Type"], "application/pdf")
        self.assertTrue(pdf_resp.content.startswith(b"%PDF-"))
        self.assertIn("attachment; filename=", pdf_resp["Content-Disposition"])

        text = _extract_pdf_text(pdf_resp.content)
        self.assertIn("Manohar Reddy", text)
        self.assertIn("manohar_test", text)
        self.assertIn("Flat Barbell Bench Press", text)
        self.assertNotIn("Wide-Grip Lat Pulldown", text)
        self.assertNotIn("Barbell Back Squat", text)

    def test_water_history_filters_and_filtered_pdf(self):
        # Last 30 days filter shows today's entry
        last30_resp = self.client.get(reverse("water:tracker"), {"period": "last_30"})
        self.assertEqual(last30_resp.status_code, 200)
        self.assertContains(last30_resp, self.today.strftime("%A, %b %d, %Y"))
        self.assertContains(last30_resp, "Export PDF")

        # Filtered PDF for December 2026 includes 1 L but not 750 ml (Nov 5)
        pdf_resp = self.client.get(
            reverse("water:export_water_history_pdf"),
            {"period": "month", "month": "2026-12"},
        )
        self.assertEqual(pdf_resp.status_code, 200)
        self.assertEqual(pdf_resp["Content-Type"], "application/pdf")
        text = _extract_pdf_text(pdf_resp.content)
        self.assertIn("Manohar Reddy", text)
        self.assertIn("Water Intake History Report", text)
        self.assertIn("1 L", text)
        self.assertNotIn("750 ml", text)

    def test_diet_history_filters_and_filtered_pdf(self):
        resp = self.client.get(reverse("nutrition:tracker"), {"period": "month", "month": "2026-12"})
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Export PDF")

        pdf_resp = self.client.get(
            reverse("nutrition:export_diet_history_pdf"),
            {"period": "month", "month": "2026-12"},
        )
        self.assertEqual(pdf_resp.status_code, 200)
        self.assertEqual(pdf_resp["Content-Type"], "application/pdf")
        text = _extract_pdf_text(pdf_resp.content)
        self.assertIn("Manohar Reddy", text)
        self.assertIn("Protein Oats December", text)
        self.assertNotIn("Chicken Curry November", text)

    def test_progress_history_filters_and_filtered_pdf_daily_and_grouped(self):
        # Filtered PDF (daily)
        daily_pdf = self.client.get(
            reverse("accounts:export_progress_history_pdf"),
            {"view": "all", "period": "range", "date_from": "2026-12-01", "date_to": "2026-12-31"},
        )
        self.assertEqual(daily_pdf.status_code, 200)
        self.assertEqual(daily_pdf["Content-Type"], "application/pdf")
        daily_text = _extract_pdf_text(daily_pdf.content)
        self.assertIn("Manohar Reddy", daily_text)
        self.assertIn("Dec progress note", daily_text)
        self.assertNotIn("Nov progress note", daily_text)

        # Filtered PDF (monthly grouped)
        monthly_pdf = self.client.get(
            reverse("accounts:export_progress_history_pdf"),
            {"view": "monthly", "period": "year", "year": "2026"},
        )
        self.assertEqual(monthly_pdf.status_code, 200)
        self.assertEqual(monthly_pdf["Content-Type"], "application/pdf")
        monthly_text = _extract_pdf_text(monthly_pdf.content)
        self.assertIn("Manohar Reddy", monthly_text)
        self.assertIn("December 2026", monthly_text)
        self.assertIn("November 2026", monthly_text)

    def test_reversed_custom_range_swaps_cleanly(self):
        today_minus_1 = (self.today - timedelta(days=1)).isoformat()
        resp = self.client.get(
            reverse("workouts:workout_history"),
            {"period": "range", "date_from": "2026-12-31", "date_to": "2026-12-01"},
        )
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Flat Barbell Bench Press")
        self.assertNotContains(resp, "Wide-Grip Lat Pulldown")
        self.assertTrue(today_minus_1)  # sanity
