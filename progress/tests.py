"""Tests for Progress Tracking cadence plans, body measurements, photos, and history."""

import io
import tempfile
from datetime import date
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from PIL import Image

from .models import (
    ProgressEntry,
    ProgressGoalMilestone,
    ProgressPhoto,
    ProgressPlanPreference,
    compute_bmi_weight_ranges,
    format_feet_inches,
)

User = get_user_model()


def _make_test_image(name: str = "check_in.png", color: tuple[int, int, int] = (34, 197, 94)):
    """Create a minimal valid PNG SimpleUploadedFile in memory for upload tests."""
    buf = io.BytesIO()
    Image.new("RGB", (32, 32), color=color).save(buf, format="PNG")
    buf.seek(0)
    return SimpleUploadedFile(name, buf.read(), content_type="image/png")


class ProgressPlanSetupTests(TestCase):
    """Verify Every Day, Weekly, and Monthly plan selection before logging check-ins."""

    def setUp(self):
        self.user = User.objects.create_user(
            username="progress_athlete",
            email="progress@example.com",
            password="StrongGymPassword!99",
        )
        self.url = reverse("accounts:progress_tracking")

    def test_first_visit_shows_plan_setup_and_locks_checkin_form(self):
        self.client.force_login(self.user)
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Select Your Progress Plan")
        self.assertContains(response, "Every Day")
        self.assertContains(response, "Weekly")
        self.assertContains(response, "Monthly")
        self.assertContains(response, "progress-checkin-card is-locked")

    def test_cannot_log_entry_before_saving_progress_plan(self):
        self.client.force_login(self.user)
        response = self.client.post(
            self.url,
            {
                "action": "save_entry",
                "date": "2026-12-14",
                "weight_kg": "75.5",
            },
            follow=True,
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Please choose and save your progress plan first.")
        self.assertEqual(ProgressEntry.objects.filter(user=self.user).count(), 0)

    def test_save_weekly_saturday_plan_unlocks_tracking_and_displays_summary(self):
        self.client.force_login(self.user)
        response = self.client.post(
            self.url,
            {
                "action": "save_plan",
                "goal_type": "bulk",
                "starting_weight_kg": "63",
                "target_weight_kg": "65",
                "height_cm": "175",
                "frequency": "weekly",
                "weekly_day": "5",  # Saturday
                "measurement_unit": "in",
            },
            follow=True,
        )

        self.assertEqual(response.status_code, 200)
        pref = ProgressPlanPreference.objects.get(user=self.user)
        self.assertTrue(pref.setup_completed)
        self.assertEqual(pref.goal_type, ProgressPlanPreference.GOAL_BULK)
        self.assertEqual(pref.starting_weight_kg, Decimal("63"))
        self.assertEqual(pref.target_weight_kg, Decimal("65"))
        self.assertEqual(pref.height_cm, Decimal("175"))
        self.assertEqual(pref.frequency, ProgressPlanPreference.FREQUENCY_WEEKLY)
        self.assertEqual(pref.weekly_day, 5)
        self.assertContains(response, "Weekly • Every Saturday")
        self.assertContains(response, "Current BMI: <strong>20.6</strong>")
        self.assertContains(response, "Target BMI: <strong>21.2</strong>")
        self.assertContains(response, "+2 kg to target")
        self.assertNotContains(response, "progress-checkin-card is-locked")

    def test_save_monthly_plan_and_month_end_clamping(self):
        self.client.force_login(self.user)
        response = self.client.post(
            self.url,
            {
                "action": "save_plan",
                "goal_type": "cut",
                "starting_weight_kg": "82",
                "target_weight_kg": "75",
                "height_cm": "176",
                "frequency": "monthly",
                "monthly_day": "31",
                "measurement_unit": "cm",
            },
            follow=True,
        )

        self.assertEqual(response.status_code, 200)
        pref = ProgressPlanPreference.objects.get(user=self.user)
        self.assertEqual(pref.summary_text(), "Monthly • Every 31st of the month")
        self.assertEqual(pref.next_checkin_date(date(2026, 2, 10)), date(2026, 2, 28))
        self.assertTrue(pref.is_due_on(date(2026, 2, 28)))

    def test_reopen_plan_allows_changing_to_daily(self):
        ProgressPlanPreference.objects.create(
            user=self.user,
            goal_type=ProgressPlanPreference.GOAL_BULK,
            starting_weight_kg=Decimal("63"),
            target_weight_kg=Decimal("65"),
            height_cm=Decimal("175"),
            frequency=ProgressPlanPreference.FREQUENCY_WEEKLY,
            weekly_day=5,
            setup_completed=True,
        )
        self.client.force_login(self.user)

        reopen_resp = self.client.post(self.url, {"action": "reopen_plan"}, follow=True)
        self.assertContains(reopen_resp, "Select Your Progress Plan")

        save_resp = self.client.post(
            self.url,
            {
                "action": "save_plan",
                "goal_type": "bulk",
                "starting_weight_kg": "63",
                "target_weight_kg": "65",
                "height_cm": "175",
                "frequency": "daily",
                "measurement_unit": "in",
            },
            follow=True,
        )
        self.assertContains(save_resp, "Every Day")

    def test_bulk_and_cut_directional_validation_rejects_mismatched_target(self):
        self.client.force_login(self.user)
        bad_bulk = self.client.post(
            self.url,
            {
                "action": "save_plan",
                "goal_type": "bulk",
                "starting_weight_kg": "70",
                "target_weight_kg": "65",
                "frequency": "weekly",
                "weekly_day": "5",
            },
            follow=True,
        )
        self.assertContains(
            bad_bulk,
            "For Bulk (Weight Gain), Target Weight must be higher than Current Weight.",
        )

        bad_cut = self.client.post(
            self.url,
            {
                "action": "save_plan",
                "goal_type": "cut",
                "starting_weight_kg": "65",
                "target_weight_kg": "70",
                "frequency": "weekly",
                "weekly_day": "5",
            },
            follow=True,
        )
        self.assertContains(
            bad_cut,
            "For Cut (Weight Loss), Target Weight must be lower than Current Weight.",
        )


class ProgressMeasurementsPhotosAndHistoryTests(TestCase):
    """Verify body measurements, optional height, date photo uploads, and history views."""

    def setUp(self):
        self.user = User.objects.create_user(
            username="body_builder",
            email="builder@example.com",
            password="StrongGymPassword!99",
        )
        self.other_user = User.objects.create_user(
            username="other_builder",
            email="otherbuilder@example.com",
            password="StrongGymPassword!99",
        )
        ProgressPlanPreference.objects.create(
            user=self.user,
            frequency=ProgressPlanPreference.FREQUENCY_WEEKLY,
            weekly_day=5,
            measurement_unit=ProgressPlanPreference.UNIT_INCHES,
            setup_completed=True,
        )
        self.url = reverse("accounts:progress_tracking")

    def test_save_weight_and_additional_measurements_with_height_skipped(self):
        self.client.force_login(self.user)
        response = self.client.post(
            self.url,
            {
                "action": "save_entry",
                "date": "2026-12-12",
                "measurement_unit": "in",
                "weight_kg": "76.4",
                "height_cm": "",  # Height skipped intentionally
                "chest_size": "41.5",
                "biceps_size": "15.5",
                "waist_size": "32",
                "thigh_size": "23.5",
                "calf_size": "15.2",
                "notes": "Saturday morning weigh-in",
            },
            follow=True,
        )

        self.assertEqual(response.status_code, 200)
        entry = ProgressEntry.objects.get(user=self.user, date=date(2026, 12, 12))
        self.assertEqual(entry.weight_kg, Decimal("76.4"))
        self.assertIsNone(entry.height_cm)
        self.assertEqual(entry.chest_size, Decimal("41.5"))
        self.assertEqual(entry.biceps_size, Decimal("15.5"))
        self.assertEqual(entry.waist_size, Decimal("32"))
        self.assertEqual(entry.thigh_size, Decimal("23.5"))
        self.assertEqual(entry.calf_size, Decimal("15.2"))

        self.assertContains(response, "76.4 kg")
        self.assertContains(response, "41.5 in")
        self.assertContains(response, "15.5 in")
        self.assertContains(response, "Calf Muscle")
        self.assertContains(response, "Saturday morning weigh-in")

    def test_upload_photos_for_specific_date_places_photos_and_details_in_history(self):
        self.client.force_login(self.user)
        with tempfile.TemporaryDirectory() as tmp_media:
            with override_settings(MEDIA_ROOT=tmp_media):
                front_photo = _make_test_image("front_pose.png", (34, 197, 94))
                back_photo = _make_test_image("back_pose.png", (56, 189, 248))
                response = self.client.post(
                    self.url,
                    {
                        "action": "save_entry",
                        "date": "2026-12-12",
                        "measurement_unit": "in",
                        "weight_kg": "75.8",
                        "height_cm": "176",
                        "chest_size": "42",
                        "photo_caption": "Saturday Check-In",
                        "photos": [front_photo, back_photo],
                    },
                    follow=True,
                )

                self.assertEqual(response.status_code, 200)
                entry = ProgressEntry.objects.get(user=self.user, date=date(2026, 12, 12))
                self.assertEqual(entry.photos.count(), 2)

                html = response.content.decode("utf-8")
                history_section = html[html.index("progress-history-section") :]
                photo_pos = history_section.index("history-photos-top")
                details_pos = history_section.index("progress-details-grid")
                self.assertLess(photo_pos, details_pos)
                self.assertIn("Saturday Check-In", history_section)
                self.assertIn("24.5", history_section)  # Computed BMI from 75.8 / 1.76^2
                # Entry/upload form space clears immediately after saving while history keeps the photos.
                self.assertNotContains(response, "Already Stored for")
                self.assertEqual(response.context["loaded_photos"], [])
                self.assertIsNone(response.context["loaded_entry"])

                # Explicitly reopening the date via Edit / Add Photos still loads existing photos.
                edit_resp = self.client.get(f"{self.url}?date=2026-12-12")
                self.assertContains(edit_resp, "Already Stored for")
                self.assertEqual(len(edit_resp.context["loaded_photos"]), 2)

    def test_invalid_non_image_upload_is_rejected_cleanly(self):
        self.client.force_login(self.user)
        bad_file = SimpleUploadedFile("notes.txt", b"not an image at all", content_type="text/plain")
        response = self.client.post(
            self.url,
            {
                "action": "save_entry",
                "date": "2026-12-13",
                "weight_kg": "75.5",
                "photos": [bad_file],
            },
            follow=True,
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "is not a valid image file")
        self.assertEqual(ProgressEntry.objects.filter(user=self.user).count(), 0)
        self.assertEqual(ProgressPhoto.objects.filter(user=self.user).count(), 0)

    def test_weekly_monthly_yearly_history_views_and_user_scoped_delete(self):
        with tempfile.TemporaryDirectory() as tmp_media:
            with override_settings(MEDIA_ROOT=tmp_media):
                entry1 = ProgressEntry.objects.create(
                    user=self.user,
                    date=date(2026, 12, 5),
                    weight_kg=Decimal("78.0"),
                    height_cm=Decimal("176"),
                    waist_size=Decimal("33"),
                )
                entry2 = ProgressEntry.objects.create(
                    user=self.user,
                    date=date(2026, 12, 12),
                    weight_kg=Decimal("76.5"),
                    waist_size=Decimal("32"),
                )
                photo = ProgressPhoto.objects.create(
                    entry=entry2,
                    user=self.user,
                    image=_make_test_image("dec12.png"),
                    caption="Front Pose",
                )
                other_entry = ProgressEntry.objects.create(
                    user=self.other_user,
                    date=date(2026, 12, 12),
                    weight_kg=Decimal("90.0"),
                )

                self.client.force_login(self.user)
                all_resp = self.client.get(self.url)
                self.assertContains(all_resp, "-1.5 kg")

                weekly_resp = self.client.get(f"{self.url}?view=weekly")
                self.assertContains(weekly_resp, "Week 49, 2026")
                self.assertContains(weekly_resp, "Week 50, 2026")

                monthly_resp = self.client.get(f"{self.url}?view=monthly")
                self.assertContains(monthly_resp, "December 2026")
                self.assertContains(monthly_resp, "Front Pose")

                yearly_resp = self.client.get(f"{self.url}?view=yearly")
                self.assertContains(yearly_resp, "2026")

                # Deleting another user's entry must be ignored.
                self.client.post(
                    self.url,
                    {"action": "delete_entry", "entry_id": other_entry.id},
                )
                self.assertTrue(ProgressEntry.objects.filter(id=other_entry.id).exists())

                # User can delete their own photo and keep entry measurements.
                self.client.post(
                    self.url,
                    {"action": "delete_photo", "photo_id": photo.id},
                )
                self.assertFalse(ProgressPhoto.objects.filter(id=photo.id).exists())
                self.assertTrue(ProgressEntry.objects.filter(id=entry1.id).exists())
                self.assertTrue(ProgressEntry.objects.filter(id=entry2.id).exists())

    def test_bulk_progression_updates_live_bmi_and_remaining_weight_to_target(self):
        pref = ProgressPlanPreference.objects.get(user=self.user)
        pref.goal_type = ProgressPlanPreference.GOAL_BULK
        pref.starting_weight_kg = Decimal("63")
        pref.target_weight_kg = Decimal("65")
        pref.height_cm = Decimal("175")
        pref.save()

        self.client.force_login(self.user)
        # Week 1: 63.5 kg -> BMI 20.7, +1.5 kg to target
        w1 = self.client.post(
            self.url,
            {
                "action": "save_entry",
                "date": "2026-12-05",
                "weight_kg": "63.5",
                "measurement_unit": "in",
            },
            follow=True,
        )
        self.assertContains(w1, "Current BMI: <strong>20.7</strong>")
        self.assertContains(w1, "Target BMI: <strong>21.2</strong>")
        self.assertContains(w1, "+1.5 kg more to gain to target (65 kg)")
        self.assertContains(w1, "+1.5 kg to target")

        # Week 2: 64 kg -> BMI 20.9, +1 kg to target
        w2 = self.client.post(
            self.url,
            {
                "action": "save_entry",
                "date": "2026-12-12",
                "weight_kg": "64",
                "measurement_unit": "in",
            },
            follow=True,
        )
        self.assertContains(w2, "Current BMI: <strong>20.9</strong>")
        self.assertContains(w2, "+1 kg more to gain to target (65 kg)")
        self.assertContains(w2, "+1 kg to target")

    def test_cut_progression_tracks_remaining_weight_loss_to_target(self):
        pref = ProgressPlanPreference.objects.get(user=self.user)
        pref.goal_type = ProgressPlanPreference.GOAL_CUT
        pref.starting_weight_kg = Decimal("80")
        pref.target_weight_kg = Decimal("72")
        pref.height_cm = Decimal("175")
        pref.save()

        self.client.force_login(self.user)
        resp = self.client.post(
            self.url,
            {
                "action": "save_entry",
                "date": "2026-12-12",
                "weight_kg": "78",
                "measurement_unit": "in",
            },
            follow=True,
        )
        self.assertContains(resp, "Current BMI: <strong>25.5</strong>")
        self.assertContains(resp, "Target BMI: <strong>23.5</strong>")
        self.assertContains(resp, "-6 kg to target")
        self.assertContains(resp, "-6 kg more to lose to target (72 kg)")

        reached = self.client.post(
            self.url,
            {
                "action": "save_entry",
                "date": "2026-12-19",
                "weight_kg": "71.5",
                "measurement_unit": "in",
            },
            follow=True,
        )
        self.assertContains(reached, "Target reached (-0.5 kg)")

    def test_height_based_bmi_weight_ranges_and_reference_modal(self):
        self.assertEqual(format_feet_inches(Decimal("177.8")), "5'10\"")
        ranges = compute_bmi_weight_ranges(Decimal("178"))
        self.assertIsNotNone(ranges)
        self.assertEqual(ranges["height_ft_in"], "5'10\"")
        self.assertEqual(ranges["healthy_range_text"], "58.6 – 78.9 kg")
        self.assertEqual(ranges["underweight_cutoff_text"], "Below 58.6 kg")

        pref = ProgressPlanPreference.objects.get(user=self.user)
        pref.goal_type = ProgressPlanPreference.GOAL_BULK
        pref.starting_weight_kg = Decimal("63")
        pref.target_weight_kg = Decimal("65")
        pref.height_cm = Decimal("178")
        pref.save()

        self.client.force_login(self.user)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        html = response.content.decode("utf-8")

        self.assertContains(response, "Current BMI: <strong>19.9</strong>")
        self.assertContains(response, "Target BMI: <strong>20.5</strong>")
        self.assertIn("58.6 – 78.9 kg", html)
        self.assertIn("data-open-bmi-modal", html)
        self.assertIn('id="bmi-reference-modal"', html)
        self.assertIn("Overweight (Fatty / Excess Fat)", html)
        self.assertIn("Obese (High Body Fat)", html)
        self.assertIn("BMI = Weight (kg)", html)
        self.assertIn("Healthy Weight Range (kg) = 18.5", html)

    def test_reaching_target_allows_archiving_milestone_and_setting_new_target(self):
        pref = ProgressPlanPreference.objects.get(user=self.user)
        pref.goal_type = ProgressPlanPreference.GOAL_BULK
        pref.starting_weight_kg = Decimal("63")
        pref.target_weight_kg = Decimal("65")
        pref.height_cm = Decimal("178")
        pref.save()

        self.client.force_login(self.user)
        # User reaches 65 kg within 2 weeks -> target-reached panel should appear.
        reached_resp = self.client.post(
            self.url,
            {
                "action": "save_entry",
                "date": "2026-12-28",
                "weight_kg": "65",
                "measurement_unit": "in",
            },
            follow=True,
        )
        self.assertContains(reached_resp, "Lock In &amp; Set New Target")

        # User sets next target to 70 kg Bulk.
        advance_resp = self.client.post(
            self.url,
            {
                "action": "set_new_target",
                "goal_type": "bulk",
                "new_target_weight_kg": "70",
            },
            follow=True,
        )
        self.assertEqual(advance_resp.status_code, 200)
        pref.refresh_from_db()
        self.assertEqual(pref.starting_weight_kg, Decimal("65"))
        self.assertEqual(pref.target_weight_kg, Decimal("70"))
        self.assertEqual(ProgressGoalMilestone.objects.filter(user=self.user).count(), 1)
        self.assertContains(advance_resp, "+5 kg more to gain to target (70 kg)")
        self.assertContains(advance_resp, "Bulk: 63 → 65 kg (Reached at 65 kg)")

    def test_use_last_height_checkbox_and_chronological_bmi_fallback(self):
        self.client.force_login(self.user)
        # First check-in sets height 175 cm, weight 70 kg -> BMI 22.9.
        self.client.post(
            self.url,
            {
                "action": "save_entry",
                "date": "2026-12-05",
                "weight_kg": "70",
                "height_cm": "175",
                "measurement_unit": "in",
            },
        )
        # Check-in page now offers checkbox to reuse 175 cm on a new date.
        page = self.client.get(f"{self.url}?date=2026-12-12")
        self.assertContains(page, "Use last entered height (175 cm")
        self.assertContains(page, 'name="use_last_height"')
        self.assertContains(page, 'data-last-height="175"')

        # Submitting with use_last_height=1 and blank height_cm saves 175 cm directly.
        resp = self.client.post(
            self.url,
            {
                "action": "save_entry",
                "date": "2026-12-12",
                "weight_kg": "72",
                "height_cm": "",
                "use_last_height": "1",
                "measurement_unit": "in",
            },
            follow=True,
        )
        entry_dec12 = ProgressEntry.objects.get(user=self.user, date=date(2026, 12, 12))
        self.assertEqual(entry_dec12.height_cm, Decimal("175"))
        self.assertContains(resp, "23.5 (Normal)")  # 72 / 1.75^2 = 23.5

        # Later height change (180 cm) must NOT retroactively change Dec 5 entry's BMI (22.9).
        self.client.post(
            self.url,
            {
                "action": "save_entry",
                "date": "2026-12-19",
                "weight_kg": "70",
                "height_cm": "180",
                "measurement_unit": "in",
            },
        )
        hist = self.client.get(self.url)
        cards_by_date = {c["date_iso"]: c for c in hist.context["history_cards"]}
        dec5_bmi = next(d["value"] for d in cards_by_date["2026-12-05"]["details"] if d["label"] == "BMI")
        dec19_bmi = next(d["value"] for d in cards_by_date["2026-12-19"]["details"] if d["label"] == "BMI")
        self.assertEqual(dec5_bmi, "22.9 (Normal)")
        self.assertEqual(dec19_bmi, "21.6 (Normal)")

    def test_progress_history_paginates_five_entries_per_page_with_cumulative_count(self):
        from datetime import timedelta

        start = date(2026, 11, 1)
        for offset in range(12):
            ProgressEntry.objects.create(
                user=self.user,
                date=start + timedelta(days=offset),
                weight_kg=Decimal("70") + Decimal(offset) * Decimal("0.2"),
            )

        self.client.force_login(self.user)
        page1 = self.client.get(self.url)
        self.assertEqual(page1.status_code, 200)
        self.assertEqual(len(page1.context["history_cards"]), 5)
        self.assertEqual(page1.context["total_checkins"], 12)
        self.assertContains(page1, "Showing <strong>5</strong> of <strong>12</strong>")
        self.assertContains(page1, "Page 1 of 3")

        page2 = self.client.get(f"{self.url}?view=all&page=2")
        self.assertEqual(page2.status_code, 200)
        self.assertEqual(len(page2.context["history_cards"]), 5)
        self.assertContains(page2, "Showing <strong>10</strong> of <strong>12</strong>")
        self.assertContains(page2, "view=all&amp;page=3#progress-history")

        page3 = self.client.get(f"{self.url}?view=all&page=3")
        self.assertEqual(page3.status_code, 200)
        self.assertEqual(len(page3.context["history_cards"]), 2)
        self.assertContains(page3, "Showing <strong>12</strong> of <strong>12</strong>")

    def test_photo_downloads_single_bunch_history_and_user_isolation(self):
        import io
        import zipfile
        from .models import ProgressPhotoDownload

        other_user = User.objects.create_user(
            username="other_dl_user",
            email="otherdl@example.com",
            password="StrongGymPassword!99",
        )
        self.client.force_login(self.user)
        with tempfile.TemporaryDirectory() as tmp_media:
            with override_settings(MEDIA_ROOT=tmp_media):
                p1 = _make_test_image("front.png", (37, 99, 235))
                p2 = _make_test_image("back.png", (109, 92, 231))
                self.client.post(
                    self.url,
                    {
                        "action": "save_entry",
                        "date": "2026-12-20",
                        "weight_kg": "74",
                        "photo_caption": "Check-in Pose",
                        "photos": [p1, p2],
                    },
                )
                entry = ProgressEntry.objects.get(user=self.user, date=date(2026, 12, 20))
                photos = list(entry.photos.all())
                self.assertEqual(len(photos), 2)

                # Single download streams image attachment and records history.
                single_url = reverse("accounts:download_progress_photo", args=[photos[0].id])
                single_resp = self.client.get(single_url)
                self.assertEqual(single_resp.status_code, 200)
                self.assertIn("attachment; filename=", single_resp["Content-Disposition"])
                self.assertGreater(len(single_resp.content), 0)

                # Bunch download returns valid ZIP with both photos and records history.
                bunch_url = reverse("accounts:download_entry_photos", args=[entry.id])
                bunch_resp = self.client.get(bunch_url)
                self.assertEqual(bunch_resp.status_code, 200)
                self.assertEqual(bunch_resp["Content-Type"], "application/zip")
                self.assertIn(".zip", bunch_resp["Content-Disposition"])
                with zipfile.ZipFile(io.BytesIO(bunch_resp.content), "r") as zf:
                    self.assertEqual(len(zf.namelist()), 2)

                self.assertEqual(ProgressPhotoDownload.objects.filter(user=self.user).count(), 2)

                # Top download history JSON + rendered header icon/sidebar structure.
                json_resp = self.client.get(reverse("accounts:photo_downloads_json"))
                self.assertEqual(json_resp.status_code, 200)
                payload = json_resp.json()
                self.assertEqual(payload["count"], 2)
                self.assertEqual(payload["unread_count"], 2)
                self.assertEqual(payload["items"][0]["download_type"], "bunch")
                self.assertEqual(payload["items"][0]["entry_date_display"], "Dec 20, 2026")

                page_resp = self.client.get(self.url)
                self.assertContains(page_resp, "data-downloads-toggle")
                self.assertContains(page_resp, 'data-downloads-badge >2</span>')

                # Opening downloads dropdown marks notifications seen and clears the badge.
                mark_resp = self.client.post(reverse("accounts:mark_photo_downloads_seen"))
                self.assertEqual(mark_resp.status_code, 200)
                self.assertEqual(mark_resp.json()["unread_count"], 0)

                after_json = self.client.get(reverse("accounts:photo_downloads_json")).json()
                self.assertEqual(after_json["count"], 2)
                self.assertEqual(after_json["unread_count"], 0)
                after_page = self.client.get(self.url)
                self.assertContains(after_page, 'data-downloads-badge hidden>0</span>')
                self.assertContains(page_resp, "Photo Date: Dec 20, 2026")
                self.assertContains(page_resp, "photo-download-modal")
                self.assertContains(page_resp, "sidebar-slot")
                self.assertContains(page_resp, "sidebar-label")

                # Another user cannot download this user's photos.
                self.client.force_login(other_user)
                self.assertEqual(self.client.get(single_url).status_code, 404)
                self.assertEqual(self.client.get(bunch_url).status_code, 404)
