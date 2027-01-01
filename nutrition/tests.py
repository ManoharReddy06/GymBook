"""Tests for Diet & Calories Tracker, Indian food catalog, meal slots, and Analytics."""

from datetime import date, timedelta
from decimal import Decimal
import io
import sys

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse
from PIL import Image, ImageDraw, ImageFont
from reportlab.pdfgen import canvas

from .constants import INDIAN_GYM_FOODS
from .importer import (
    build_existing_food_match_index,
    find_duplicate_food_name,
    parse_diet_text,
)
from .models import CustomFoodItem, FoodLog, NutritionGoalPreference

User = get_user_model()


class DietTrackerTests(TestCase):
    """Verify food library cards, meal-time logging, custom foods, pagination, and Analytics."""

    def setUp(self):
        self.user = User.objects.create_user(
            username="diet_user",
            email="diet@example.com",
            password="StrongGymPassword!99",
        )
        self.other_user = User.objects.create_user(
            username="other_diet",
            email="otherdiet@example.com",
            password="StrongGymPassword!99",
        )
        self.url = reverse("nutrition:tracker")

    def test_requires_authentication(self):
        resp = self.client.get(self.url)
        self.assertRedirects(resp, f"{reverse('accounts:login')}?next={self.url}")

    def test_renders_indian_gym_food_cards_and_sidebar_link(self):
        self.client.force_login(self.user)
        resp = self.client.get(self.url)
        self.assertEqual(resp.status_code, 200)
        self.assertGreaterEqual(len(INDIAN_GYM_FOODS), 60)
        for sample in (
            "Boiled Whole Egg",
            "Chicken Breast (Cooked)",
            "Protein Oats (Dry)",
            "Toned Milk",
            "Banana",
            "Peanut Butter",
            "Soya Chunks (Dry)",
            "Paneer (Regular)",
            "Roasted Chana (Bhuna)",
            "Cucumber / Kheera",
            "Curd / Dahi (Toned)",
        ):
            self.assertContains(resp, sample)
        self.assertContains(resp, "Early Morning")
        self.assertContains(resp, "Pre-Workout")
        self.assertContains(resp, "Morning Breakfast")
        self.assertContains(resp, "Afternoon Lunch")
        self.assertContains(resp, "Evening Snack")
        self.assertContains(resp, "Night Dinner")
        self.assertContains(resp, "Diet Tracker")

    def test_logs_countable_and_weight_foods_by_meal_slot_and_shows_in_analytics(self):
        self.client.force_login(self.user)
        d = "2026-12-26"

        # 50g protein oats + 250ml milk (Morning Breakfast)
        self.client.post(
            self.url,
            {"action": "add_food", "date": d, "meal_slot": "breakfast", "food_key": "protein_oats", "quantity": "50"},
        )
        self.client.post(
            self.url,
            {"action": "add_food", "date": d, "meal_slot": "breakfast", "food_key": "toned_milk", "quantity": "250"},
        )
        # 1 banana (Pre-Workout, countable)
        self.client.post(
            self.url,
            {"action": "add_food", "date": d, "meal_slot": "pre_workout", "food_key": "banana", "quantity": "1"},
        )
        # 200g chicken breast + 200g rice + 100g curd (Night Dinner)
        self.client.post(
            self.url,
            {"action": "add_food", "date": d, "meal_slot": "dinner", "food_key": "chicken_breast_cooked", "quantity": "200"},
        )
        self.client.post(
            self.url,
            {"action": "add_food", "date": d, "meal_slot": "dinner", "food_key": "white_rice_cooked", "quantity": "200"},
        )
        resp = self.client.post(
            self.url,
            {"action": "add_food", "date": d, "meal_slot": "dinner", "food_key": "curd_dahi", "quantity": "100"},
            follow=True,
        )

        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Pre-Workout")
        self.assertContains(resp, "Morning Breakfast")
        self.assertContains(resp, "Night Dinner")
        self.assertContains(resp, "1 pc")

        # Expected macros:
        # Oats 50g: 195 kcal, 11g P | Milk 250ml: 145 kcal, 7.8g P | Banana 1: 105 kcal, 1.3g P
        # Chicken 200g: 330 kcal, 62g P | Rice 200g: 260 kcal, 5.4g P | Curd 100g: 61 kcal, 3.4g P
        # Total: 1096 kcal, 90.9g P
        self.assertEqual(resp.context["total_kcal_display"], "1096")
        self.assertEqual(resp.context["total_protein_display"], "90.9")

        analytics_resp = self.client.get(reverse("analytics:dashboard"))
        self.assertEqual(analytics_resp.status_code, 200)
        self.assertContains(analytics_resp, "Daily Calories &amp; Protein Intake")
        self.assertContains(analytics_resp, "analytics-nutrition-chart")
        self.assertEqual(
            analytics_resp.context["chart_payload"]["nutrition_day_series"][0]["kcal"],
            1096.0,
        )
        self.assertEqual(
            analytics_resp.context["chart_payload"]["nutrition_day_series"][0]["protein"],
            90.9,
        )

    def test_custom_food_goals_and_user_isolation(self):
        self.client.force_login(self.user)
        d = "2026-12-26"

        self.client.post(
            self.url,
            {"action": "update_goals", "date": d, "daily_calories_goal": "2800", "daily_protein_goal_g": "150"},
        )
        pref = NutritionGoalPreference.objects.get(user=self.user)
        self.assertEqual(pref.daily_calories_goal, 2800)
        self.assertEqual(pref.daily_protein_goal_g, 150)

        self.client.post(
            self.url,
            {
                "action": "add_custom_food",
                "date": d,
                "custom_name": "Pintola High Protein Oats",
                "custom_category": "grains_breakfast",
                "custom_unit": "g",
                "custom_base_qty": "100",
                "custom_kcal": "400",
                "custom_protein": "26",
                "custom_carbs": "52",
                "custom_fat": "9",
                "custom_is_veg": "1",
            },
        )
        custom = CustomFoodItem.objects.get(user=self.user)
        resp = self.client.post(
            self.url,
            {
                "action": "add_food",
                "date": d,
                "meal_slot": "breakfast",
                "food_key": f"custom_{custom.id}",
                "quantity": "50",
            },
            follow=True,
        )
        self.assertContains(resp, "Pintola High Protein Oats")
        self.assertEqual(resp.context["total_kcal_display"], "200")
        self.assertEqual(resp.context["total_protein_display"], "13")

        log = FoodLog.objects.get(user=self.user)
        # Other user cannot delete or log this user's custom food/log.
        self.client.force_login(self.other_user)
        self.client.post(self.url, {"action": "delete_log", "date": d, "log_id": str(log.id)})
        self.assertTrue(FoodLog.objects.filter(pk=log.id).exists())
        self.client.post(
            self.url,
            {"action": "delete_custom_food", "date": d, "custom_id": str(custom.id)},
        )
        self.assertTrue(CustomFoodItem.objects.filter(pk=custom.id).exists())

    def test_diet_history_paginates_five_days_per_page(self):
        start = date(2026, 12, 1)
        for offset in range(12):
            FoodLog.objects.create(
                user=self.user,
                date=start + timedelta(days=offset),
                meal_slot="lunch",
                food_key="chicken_breast_cooked",
                food_name="Chicken Breast (Cooked)",
                category="protein_meat",
                quantity=Decimal("200"),
                unit="g",
                calories=Decimal("330"),
                protein_g=Decimal("62"),
            )

        self.client.force_login(self.user)
        p1 = self.client.get(self.url)
        self.assertEqual(len(p1.context["history_days"]), 5)
        self.assertContains(p1, "Showing <strong>5</strong> of <strong>12</strong>")

        p2 = self.client.get(f"{self.url}?page=2")
        self.assertEqual(len(p2.context["history_days"]), 5)
        self.assertContains(p2, "Showing <strong>10</strong> of <strong>12</strong>")

        p3 = self.client.get(f"{self.url}?page=3")
        self.assertEqual(len(p3.context["history_days"]), 2)
        self.assertContains(p3, "Showing <strong>12</strong> of <strong>12</strong>")

    def test_edit_delete_and_restore_builtin_and_custom_foods_per_user(self):
        self.client.force_login(self.user)
        d = "2026-12-29"

        # Log Boiled Whole Egg first to ensure deleting it later keeps history safe.
        self.client.post(
            self.url,
            {"action": "add_food", "date": d, "meal_slot": "breakfast", "food_key": "boiled_egg", "quantity": "2"},
        )
        self.assertEqual(FoodLog.objects.filter(user=self.user).count(), 1)

        # Edit built-in Boiled Whole Egg for this user only.
        resp = self.client.post(
            self.url,
            {
                "action": "edit_food",
                "date": d,
                "food_key": "boiled_egg",
                "edit_name": "Desi Boiled Egg",
                "edit_category": "protein_meat",
                "edit_unit": "piece",
                "edit_base_qty": "1",
                "edit_kcal": "80",
                "edit_protein": "6.5",
                "edit_carbs": "0.5",
                "edit_fat": "5.2",
                "edit_note": "Farm egg",
            },
            follow=True,
        )
        self.assertContains(resp, "Desi Boiled Egg")
        edited = CustomFoodItem.objects.get(user=self.user, base_key="boiled_egg")
        self.assertEqual(edited.kcal_per_base, Decimal("80.0"))

        # Other user still sees untouched default Boiled Whole Egg.
        self.client.force_login(self.other_user)
        other_resp = self.client.get(self.url)
        self.assertContains(other_resp, "Boiled Whole Egg")
        self.assertNotContains(other_resp, "Desi Boiled Egg")

        # Delete (hide) built-in egg for self.user; past FoodLog stays intact.
        self.client.force_login(self.user)
        del_resp = self.client.post(
            self.url,
            {"action": "delete_food", "date": d, "food_key": "boiled_egg"},
            follow=True,
        )
        self.assertNotContains(del_resp, 'data-food-key="boiled_egg"')
        self.assertEqual(del_resp.context["hidden_defaults_count"], 1)
        self.assertEqual(FoodLog.objects.filter(user=self.user).count(), 1)

        # Restore deleted defaults brings Boiled Whole Egg back.
        rest_resp = self.client.post(
            self.url,
            {"action": "restore_hidden_defaults", "date": d},
            follow=True,
        )
        self.assertEqual(rest_resp.context["hidden_defaults_count"], 0)
        self.assertContains(rest_resp, 'data-food-key="boiled_egg"')

        # Edit/delete custom food with blank nutrition values.
        self.client.post(
            self.url,
            {
                "action": "add_custom_food",
                "date": d,
                "custom_name": "Eggfry",
                "custom_category": "protein_meat",
                "custom_unit": "g",
                "custom_base_qty": "100",
                "custom_kcal": "",
                "custom_protein": "",
                "custom_is_veg": "",
            },
        )
        eggfry = CustomFoodItem.objects.get(user=self.user, name="Eggfry")
        self.assertTrue(eggfry.needs_nutrition)
        self.client.post(
            self.url,
            {
                "action": "edit_food",
                "date": d,
                "food_key": f"custom_{eggfry.id}",
                "edit_name": "Egg Fry",
                "edit_category": "protein_meat",
                "edit_unit": "piece",
                "edit_base_qty": "1",
                "edit_kcal": "110",
                "edit_protein": "6.5",
                "edit_carbs": "1",
                "edit_fat": "9",
            },
        )
        eggfry.refresh_from_db()
        self.assertEqual(eggfry.name, "Egg Fry")
        self.assertFalse(eggfry.needs_nutrition)

        self.client.post(
            self.url,
            {"action": "delete_food", "date": d, "food_key": f"custom_{eggfry.id}"},
        )
        self.assertFalse(CustomFoodItem.objects.filter(pk=eggfry.id).exists())

    def test_parse_diet_text_and_duplicate_skipping(self):
        sample = "\n".join(
            [
                "Morning Breakfast",
                "sprouts 50g 2.5p",
                "eggs",
                "eggfry",
                "2 boiled eggs",
                "Quinoa Khichdi 150g 210kcal 7p",
            ]
        )
        parsed = parse_diet_text(sample)
        by_name = {item["name"].lower(): item for item in parsed}
        self.assertIn("sprouts", by_name)
        self.assertEqual(by_name["sprouts"]["base_qty"], Decimal("50.0"))
        self.assertEqual(by_name["sprouts"]["protein"], Decimal("2.5"))
        self.assertIsNone(by_name["sprouts"]["kcal"])
        self.assertIn("eggfry", by_name)
        self.assertIsNone(by_name["eggfry"]["kcal"])
        self.assertIsNone(by_name["eggfry"]["protein"])
        self.assertEqual(by_name["quinoa khichdi"]["kcal"], Decimal("210.0"))
        self.assertEqual(by_name["quinoa khichdi"]["protein"], Decimal("7.0"))

        match_index = build_existing_food_match_index(INDIAN_GYM_FOODS)
        self.assertEqual(find_duplicate_food_name("eggs", match_index), "Boiled Whole Egg")
        self.assertEqual(find_duplicate_food_name("Boiled Eggs", match_index), "Boiled Whole Egg")
        self.assertIsNone(find_duplicate_food_name("eggfry", match_index))
        self.assertIsNone(find_duplicate_food_name("Quinoa Khichdi", match_index))

    def test_import_pdf_adds_new_items_skips_duplicates_and_leaves_missing_blank(self):
        buf = io.BytesIO()
        c = canvas.Canvas(buf)
        c.drawString(72, 760, "Morning Breakfast")
        c.drawString(72, 740, "sprouts 50g 2.5p")
        c.drawString(72, 720, "eggs")
        c.drawString(72, 700, "eggfry")
        c.save()
        pdf_file = SimpleUploadedFile("diet_plan.pdf", buf.getvalue(), content_type="application/pdf")

        self.client.force_login(self.user)
        resp = self.client.post(
            self.url,
            {"action": "import_foods_file", "date": "2026-12-29", "diet_file": pdf_file},
            follow=True,
        )
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Import Results: diet_plan.pdf")
        self.assertContains(resp, "2 added")
        self.assertContains(resp, "1 skipped")
        self.assertContains(resp, "Upload Diet Chart (Image or PDF)")
        self.assertContains(resp, "food-edit-modal")
        self.assertContains(resp, "food-delete-modal")

        sprouts = CustomFoodItem.objects.get(user=self.user, name="Sprouts")
        self.assertEqual(sprouts.base_qty, Decimal("50.0"))
        self.assertEqual(sprouts.protein_per_base, Decimal("2.5"))
        self.assertIsNone(sprouts.kcal_per_base)

        eggfry = CustomFoodItem.objects.get(user=self.user, name="Eggfry")
        self.assertIsNone(eggfry.kcal_per_base)
        self.assertIsNone(eggfry.protein_per_base)

        # Trying to log an item before calories are entered directs user to Edit.
        blocked = self.client.post(
            self.url,
            {"action": "add_food", "date": "2026-12-29", "meal_slot": "breakfast", "food_key": f"custom_{eggfry.id}", "quantity": "100"},
            follow=True,
        )
        self.assertEqual(FoodLog.objects.filter(user=self.user).count(), 0)
        self.assertContains(blocked, "Edit button")

    def test_import_png_image_via_ocr(self):
        if sys.platform != "win32":
            self.skipTest("Windows OCR integration test runs on Windows.")
        img = Image.new("RGB", (900, 320), (255, 255, 255))
        draw = ImageDraw.Draw(img)
        try:
            font = ImageFont.truetype("arial.ttf", 36)
        except OSError:
            font = ImageFont.load_default()
        draw.text((40, 30), "Breakfast", fill=(0, 0, 0), font=font)
        draw.text((40, 95), "sprouts 50g 2.5p", fill=(0, 0, 0), font=font)
        draw.text((40, 160), "eggs", fill=(0, 0, 0), font=font)
        draw.text((40, 225), "eggfry", fill=(0, 0, 0), font=font)
        img_buf = io.BytesIO()
        img.save(img_buf, format="PNG")
        png_file = SimpleUploadedFile("diet_chart.png", img_buf.getvalue(), content_type="image/png")

        self.client.force_login(self.user)
        resp = self.client.post(
            self.url,
            {"action": "import_foods_file", "date": "2026-12-29", "diet_file": png_file},
            follow=True,
        )
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(CustomFoodItem.objects.filter(user=self.user, name__iexact="Eggfry").exists())
        self.assertTrue(CustomFoodItem.objects.filter(user=self.user, name__iexact="Sprouts").exists())
        # Verify OCR/import UI test above remains intact, plus test arbitrary round & decimal quantities.
        self.assertFalse(CustomFoodItem.objects.filter(user=self.user, name__iexact="Eggs").exists())

    def test_accepts_any_round_and_decimal_diet_quantities_and_macros(self):
        self.client.force_login(self.user)
        d = "2026-12-31"
        for qty in ("10", "100", "200", "250", "37.5"):
            resp = self.client.post(
                self.url,
                {
                    "action": "add_food",
                    "date": d,
                    "meal_slot": "lunch",
                    "food_key": "white_rice_cooked",
                    "quantity": qty,
                },
                follow=True,
            )
            self.assertEqual(resp.status_code, 200)
        self.assertEqual(FoodLog.objects.filter(user=self.user, date=d).count(), 5)

        # Ensure quantity input uses step="any" (not min="1" step="5", which blocked 10/100/200).
        page = self.client.get(self.url)
        self.assertContains(page, 'id="food-modal-qty-input" name="quantity" step="any" min="0.01"')
        self.assertContains(page, 'id="edit-food-protein" name="edit_protein" step="any"')
        self.assertContains(page, 'id="diet-cal-goal" name="daily_calories_goal" min="800" max="10000" step="1"')

        # Verify decimal macro values like Almonds (0.25g protein/carbs) save cleanly via edit_food.
        self.client.post(
            self.url,
            {
                "action": "edit_food",
                "date": d,
                "food_key": "almonds",
                "edit_name": "Almonds (Badam)",
                "edit_category": "fats_nuts",
                "edit_unit": "piece",
                "edit_base_qty": "1",
                "edit_kcal": "7",
                "edit_protein": "0.25",
                "edit_carbs": "0.25",
                "edit_fat": "0.6",
            },
        )
        self.assertTrue(CustomFoodItem.objects.filter(user=self.user, base_key="almonds").exists())
