"""Tests for Water Tracker container logging, pagination, isolation, and Analytics."""

from datetime import date, datetime, timedelta, timezone as dt_timezone

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from .constants import WATER_CONTAINERS
from .models import WaterGoalPreference, WaterLog

User = get_user_model()


class WaterTrackerTests(TestCase):
    """Verify container presets, daily totals, goal updates, pagination, and Analytics."""

    def setUp(self):
        self.user = User.objects.create_user(
            username="hydro_user",
            email="hydro@example.com",
            password="StrongGymPassword!99",
        )
        self.other_user = User.objects.create_user(
            username="other_hydro",
            email="otherhydro@example.com",
            password="StrongGymPassword!99",
        )
        self.url = reverse("water:tracker")

    def test_requires_authentication(self):
        resp = self.client.get(self.url)
        self.assertRedirects(resp, f"{reverse('accounts:login')}?next={self.url}")

    def test_renders_all_nine_container_image_cards_and_sidebar_link(self):
        self.client.force_login(self.user)
        resp = self.client.get(self.url)
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Water Tracker")
        self.assertEqual(len(WATER_CONTAINERS), 9)
        for item in WATER_CONTAINERS:
            self.assertContains(resp, item["label"])
            self.assertContains(resp, item["image"])

    def test_add_200ml_plus_1l_totals_1_2_liters_and_shows_in_analytics(self):
        self.client.force_login(self.user)
        target_iso = "2026-12-26"

        r1 = self.client.post(
            self.url,
            {"action": "add_water", "date": target_iso, "container_key": "200ml"},
            follow=True,
        )
        self.assertEqual(r1.status_code, 200)
        self.assertContains(r1, "200 ml")

        r2 = self.client.post(
            self.url,
            {"action": "add_water", "date": target_iso, "container_key": "1000ml"},
            follow=True,
        )
        self.assertEqual(r2.status_code, 200)
        self.assertEqual(r2.context["day_total_ml"], 1200)
        self.assertEqual(r2.context["day_total_display"], "1.2 L")
        self.assertContains(r2, "1.2 L")
        self.assertContains(r2, "1200 ml total")

        # Analytics page displays the water total, daily average, and canvas chart payload.
        analytics_resp = self.client.get(reverse("analytics:dashboard"))
        self.assertEqual(analytics_resp.status_code, 200)
        self.assertContains(analytics_resp, "Daily Water Consumption")
        self.assertContains(analytics_resp, "analytics-water-chart")
        self.assertEqual(analytics_resp.context["water_data"]["total_display"], "1.2 L")
        self.assertEqual(
            analytics_resp.context["chart_payload"]["water_day_series"][0]["liters"],
            1.2,
        )

    def test_custom_amount_goal_update_undo_and_user_isolation(self):
        self.client.force_login(self.user)
        today_iso = "2026-12-26"

        # Invalid custom amount rejected.
        bad = self.client.post(
            self.url,
            {"action": "add_water", "date": today_iso, "container_key": "custom", "custom_ml": "5"},
            follow=True,
        )
        self.assertContains(bad, "between 10 ml and 5000 ml")
        self.assertEqual(WaterLog.objects.filter(user=self.user).count(), 0)

        # Valid goal update (2.0 L) + 2 L jug reaches goal.
        self.client.post(
            self.url,
            {"action": "update_goal", "date": today_iso, "daily_goal_l": "2"},
        )
        self.assertEqual(
            WaterGoalPreference.objects.get(user=self.user).daily_goal_ml,
            2000,
        )
        reached = self.client.post(
            self.url,
            {"action": "add_water", "date": today_iso, "container_key": "2000ml"},
            follow=True,
        )
        self.assertTrue(reached.context["goal_reached"])
        self.assertContains(reached, "Goal Reached")

        log = WaterLog.objects.get(user=self.user)
        # Other user cannot delete this log.
        self.client.force_login(self.other_user)
        self.client.post(
            self.url,
            {"action": "delete_log", "date": today_iso, "log_id": str(log.id)},
        )
        self.assertTrue(WaterLog.objects.filter(pk=log.id).exists())

        # Owner can undo last entry cleanly.
        self.client.force_login(self.user)
        self.client.post(self.url, {"action": "undo_last", "date": today_iso})
        self.assertFalse(WaterLog.objects.filter(pk=log.id).exists())

    def test_daily_water_history_paginates_five_days_per_page(self):
        start = date(2026, 12, 1)
        for offset in range(12):
            WaterLog.objects.create(
                user=self.user,
                date=start + timedelta(days=offset),
                amount_ml=1000,
                container_key="1000ml",
                container_label="1 L Bottle",
            )

        self.client.force_login(self.user)
        page1 = self.client.get(self.url)
        self.assertEqual(len(page1.context["history_days"]), 5)
        self.assertContains(page1, "Showing <strong>5</strong> of <strong>12</strong>")

        page2 = self.client.get(f"{self.url}?page=2")
        self.assertEqual(len(page2.context["history_days"]), 5)
        self.assertContains(page2, "Showing <strong>10</strong> of <strong>12</strong>")

        page3 = self.client.get(f"{self.url}?page=3")
        self.assertEqual(len(page3.context["history_days"]), 2)
        self.assertContains(page3, "Showing <strong>12</strong> of <strong>12</strong>")

    def test_water_log_time_matches_ist_and_device_timezone_cookie(self):
        log = WaterLog.objects.create(
            user=self.user,
            date=date(2026, 12, 31),
            amount_ml=250,
            container_key="250ml",
            container_label="250 ml Glass",
        )
        # Fixed UTC timestamp: 2026-12-31 12:00 UTC => 05:30 PM IST / 07:00 AM New York (EST)
        WaterLog.objects.filter(pk=log.pk).update(
            created_at=datetime(2026, 12, 31, 12, 0, 0, tzinfo=dt_timezone.utc)
        )
        self.client.force_login(self.user)

        # Default server timezone is Asia/Kolkata (IST, UTC+5:30).
        ist_resp = self.client.get(f"{self.url}?date=2026-12-31")
        self.assertContains(ist_resp, "05:30 PM")
        self.assertNotContains(ist_resp, "12:00 PM")

        # Device/mobile timezone cookie overrides cleanly.
        self.client.cookies["gymbook_tz"] = "America%2FNew_York"
        ny_resp = self.client.get(f"{self.url}?date=2026-12-31")
        self.assertContains(ny_resp, "07:00 AM")

        # Invalid cookie safely falls back to Asia/Kolkata.
        self.client.cookies["gymbook_tz"] = "Not/A_Real_Zone"
        fallback_resp = self.client.get(f"{self.url}?date=2026-12-31")
        self.assertContains(fallback_resp, "05:30 PM")
