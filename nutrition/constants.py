"""Meal time slots and web-researched Indian gym food database (IFCT / USDA / standard labels)."""

MEAL_SLOTS = [
    {"key": "early_morning", "label": "Early Morning", "emoji": "\U0001f305"},
    {"key": "pre_workout", "label": "Pre-Workout", "emoji": "\u26a1"},
    {"key": "breakfast", "label": "Morning Breakfast", "emoji": "\U0001f373"},
    {"key": "post_workout", "label": "Post-Workout", "emoji": "\U0001f4aa"},
    {"key": "lunch", "label": "Afternoon Lunch", "emoji": "\U0001f35b"},
    {"key": "evening_snack", "label": "Evening Snack", "emoji": "\u2615"},
    {"key": "dinner", "label": "Night Dinner", "emoji": "\U0001f319"},
    {"key": "late_night", "label": "Late Night", "emoji": "\U0001f31c"},
]

MEAL_SLOT_BY_KEY = {slot["key"]: slot for slot in MEAL_SLOTS}
MEAL_SLOT_CHOICES = [(slot["key"], slot["label"]) for slot in MEAL_SLOTS]

FOOD_CATEGORIES = [
    {"key": "protein_meat", "label": "Eggs, Chicken & Seafood", "emoji": "\U0001f357"},
    {"key": "dairy_supps", "label": "Dairy & Supplements", "emoji": "\U0001f95b"},
    {"key": "grains_breakfast", "label": "Grains & Breakfast", "emoji": "\U0001f35a"},
    {"key": "dals_soya", "label": "Dals, Pulses & Soya", "emoji": "\U0001fad8"},
    {"key": "fruits_veggies", "label": "Fruits & Vegetables", "emoji": "\U0001f957"},
    {"key": "fats_nuts", "label": "Nuts, Seeds & Fats", "emoji": "\U0001f95c"},
]

FOOD_CATEGORY_BY_KEY = {cat["key"]: cat for cat in FOOD_CATEGORIES}

COUNTABLE_UNITS = {"piece", "slice", "scoop", "tbsp", "tsp"}

UNIT_DISPLAY = {
    "g": ("g", "grams (g)"),
    "ml": ("ml", "ml"),
    "piece": ("pc", "pieces"),
    "slice": ("slice", "slices"),
    "scoop": ("scoop", "scoops"),
    "tbsp": ("tbsp", "tablespoons"),
    "tsp": ("tsp", "teaspoons"),
}

# Nutrition values are per `base_qty` (100 for g/ml, 1 for piece/slice/scoop/tbsp/tsp).
# Sources: IFCT (Indian Food Composition Tables), USDA FoodData Central, standard Indian brands.
INDIAN_GYM_FOODS = [
    # --- Eggs, Chicken & Seafood ---
    {"key": "boiled_egg", "name": "Boiled Whole Egg", "category": "protein_meat", "emoji": "\U0001f95a", "unit": "piece", "base_qty": 1, "default_qty": 2, "kcal": 76, "protein": 6.3, "carbs": 0.6, "fat": 5.0, "is_veg": False, "note": "1 large egg (~50g)"},
    {"key": "egg_white", "name": "Egg White (Boiled)", "category": "protein_meat", "emoji": "\U0001f95a", "unit": "piece", "base_qty": 1, "default_qty": 4, "kcal": 17, "protein": 3.6, "carbs": 0.2, "fat": 0.1, "is_veg": False, "note": "1 egg white (~33g)"},
    {"key": "egg_bhurji", "name": "Egg Bhurji", "category": "protein_meat", "emoji": "\U0001f373", "unit": "g", "base_qty": 100, "default_qty": 120, "kcal": 175, "protein": 11.5, "carbs": 2.5, "fat": 13.0, "is_veg": False, "note": "Home-style with minimal oil"},
    {"key": "chicken_breast_cooked", "name": "Chicken Breast (Cooked)", "category": "protein_meat", "emoji": "\U0001f357", "unit": "g", "base_qty": 100, "default_qty": 200, "kcal": 165, "protein": 31.0, "carbs": 0.0, "fat": 3.6, "is_veg": False, "note": "Grilled/boiled boneless"},
    {"key": "chicken_breast_raw", "name": "Chicken Breast (Raw)", "category": "protein_meat", "emoji": "\U0001f357", "unit": "g", "base_qty": 100, "default_qty": 200, "kcal": 120, "protein": 22.5, "carbs": 0.0, "fat": 2.6, "is_veg": False, "note": "Weighed before cooking"},
    {"key": "chicken_curry", "name": "Chicken Curry", "category": "protein_meat", "emoji": "\U0001f35b", "unit": "g", "base_qty": 100, "default_qty": 200, "kcal": 165, "protein": 18.0, "carbs": 4.5, "fat": 8.0, "is_veg": False, "note": "Home-style gravy"},
    {"key": "chicken_thigh_cooked", "name": "Chicken Thigh (Cooked)", "category": "protein_meat", "emoji": "\U0001f357", "unit": "g", "base_qty": 100, "default_qty": 150, "kcal": 209, "protein": 26.0, "carbs": 0.0, "fat": 10.9, "is_veg": False, "note": "Skinless boneless"},
    {"key": "fish_cooked", "name": "Fish (Rohu / Tilapia, Cooked)", "category": "protein_meat", "emoji": "\U0001f41f", "unit": "g", "base_qty": 100, "default_qty": 150, "kcal": 140, "protein": 22.0, "carbs": 0.0, "fat": 5.5, "is_veg": False, "note": "Grilled or light curry"},
    {"key": "prawns_cooked", "name": "Prawns (Cooked)", "category": "protein_meat", "emoji": "\U0001f990", "unit": "g", "base_qty": 100, "default_qty": 150, "kcal": 99, "protein": 24.0, "carbs": 0.2, "fat": 0.3, "is_veg": False, "note": "Very lean protein"},
    {"key": "tuna_canned", "name": "Tuna (In Water)", "category": "protein_meat", "emoji": "\U0001f41f", "unit": "g", "base_qty": 100, "default_qty": 100, "kcal": 116, "protein": 25.5, "carbs": 0.0, "fat": 0.8, "is_veg": False, "note": "Drained weight"},
    {"key": "mutton_lean", "name": "Mutton Curry (Lean)", "category": "protein_meat", "emoji": "\U0001f356", "unit": "g", "base_qty": 100, "default_qty": 150, "kcal": 220, "protein": 20.5, "carbs": 3.5, "fat": 14.0, "is_veg": False, "note": "Moderate oil home style"},

    # --- Dairy & Supplements ---
    {"key": "whey_protein", "name": "Whey Protein Powder", "category": "dairy_supps", "emoji": "\U0001f964", "unit": "scoop", "base_qty": 1, "default_qty": 1, "kcal": 120, "protein": 24.0, "carbs": 3.0, "fat": 1.5, "is_veg": True, "note": "1 standard scoop (~30–33g)"},
    {"key": "mass_gainer", "name": "Mass Gainer", "category": "dairy_supps", "emoji": "\U0001f964", "unit": "scoop", "base_qty": 1, "default_qty": 1, "kcal": 380, "protein": 15.0, "carbs": 75.0, "fat": 2.5, "is_veg": True, "note": "1 scoop (~100g)"},
    {"key": "toned_milk", "name": "Toned Milk", "category": "dairy_supps", "emoji": "\U0001f95b", "unit": "ml", "base_qty": 100, "default_qty": 250, "kcal": 58, "protein": 3.1, "carbs": 4.7, "fat": 3.0, "is_veg": True, "note": "Standard Amul Taaza style"},
    {"key": "full_cream_milk", "name": "Full Cream Milk", "category": "dairy_supps", "emoji": "\U0001f95b", "unit": "ml", "base_qty": 100, "default_qty": 250, "kcal": 87, "protein": 3.2, "carbs": 4.7, "fat": 6.0, "is_veg": True, "note": "Rich milk for bulking"},
    {"key": "skim_milk", "name": "Skimmed Milk", "category": "dairy_supps", "emoji": "\U0001f95b", "unit": "ml", "base_qty": 100, "default_qty": 250, "kcal": 35, "protein": 3.4, "carbs": 4.9, "fat": 0.2, "is_veg": True, "note": "Low-fat cutting option"},
    {"key": "curd_dahi", "name": "Curd / Dahi (Toned)", "category": "dairy_supps", "emoji": "\U0001f95b", "unit": "g", "base_qty": 100, "default_qty": 100, "kcal": 61, "protein": 3.4, "carbs": 4.7, "fat": 3.1, "is_veg": True, "note": "1 small katori ~100g"},
    {"key": "greek_yogurt", "name": "Greek Yogurt / Hung Curd", "category": "dairy_supps", "emoji": "\U0001f95b", "unit": "g", "base_qty": 100, "default_qty": 100, "kcal": 97, "protein": 10.0, "carbs": 4.0, "fat": 4.5, "is_veg": True, "note": "Unsweetened plain"},
    {"key": "paneer", "name": "Paneer (Regular)", "category": "dairy_supps", "emoji": "\U0001f9c0", "unit": "g", "base_qty": 100, "default_qty": 100, "kcal": 265, "protein": 18.0, "carbs": 1.2, "fat": 20.8, "is_veg": True, "note": "Standard Indian cottage cheese"},
    {"key": "low_fat_paneer", "name": "Low-Fat Paneer", "category": "dairy_supps", "emoji": "\U0001f9c0", "unit": "g", "base_qty": 100, "default_qty": 100, "kcal": 170, "protein": 22.0, "carbs": 3.5, "fat": 7.5, "is_veg": True, "note": "Great lean veg protein"},
    {"key": "tofu_firm", "name": "Tofu (Firm)", "category": "dairy_supps", "emoji": "\U0001f9c0", "unit": "g", "base_qty": 100, "default_qty": 100, "kcal": 144, "protein": 17.3, "carbs": 2.8, "fat": 8.7, "is_veg": True, "note": "High-protein soy paneer"},
    {"key": "buttermilk", "name": "Buttermilk / Chaas", "category": "dairy_supps", "emoji": "\U0001f964", "unit": "ml", "base_qty": 100, "default_qty": 250, "kcal": 28, "protein": 2.0, "carbs": 2.8, "fat": 0.9, "is_veg": True, "note": "Spiced plain chaas"},
    {"key": "lassi_plain", "name": "Lassi (Unsweetened)", "category": "dairy_supps", "emoji": "\U0001f964", "unit": "ml", "base_qty": 100, "default_qty": 250, "kcal": 48, "protein": 2.8, "carbs": 4.2, "fat": 2.2, "is_veg": True, "note": "No added sugar"},

    # --- Grains & Breakfast ---
    {"key": "oats_dry", "name": "Oats (Dry)", "category": "grains_breakfast", "emoji": "\U0001f963", "unit": "g", "base_qty": 100, "default_qty": 50, "kcal": 379, "protein": 13.2, "carbs": 67.7, "fat": 6.5, "is_veg": True, "note": "Rolled or instant oats"},
    {"key": "protein_oats", "name": "Protein Oats (Dry)", "category": "grains_breakfast", "emoji": "\U0001f963", "unit": "g", "base_qty": 100, "default_qty": 50, "kcal": 390, "protein": 22.0, "carbs": 56.0, "fat": 8.0, "is_veg": True, "note": "Avg Indian high-protein oats"},
    {"key": "white_rice_cooked", "name": "White Rice (Cooked)", "category": "grains_breakfast", "emoji": "\U0001f35a", "unit": "g", "base_qty": 100, "default_qty": 200, "kcal": 130, "protein": 2.7, "carbs": 28.2, "fat": 0.3, "is_veg": True, "note": "Steamed cooked weight"},
    {"key": "brown_rice_cooked", "name": "Brown Rice (Cooked)", "category": "grains_breakfast", "emoji": "\U0001f35a", "unit": "g", "base_qty": 100, "default_qty": 200, "kcal": 112, "protein": 2.6, "carbs": 23.5, "fat": 0.9, "is_veg": True, "note": "Higher fiber complex carb"},
    {"key": "white_rice_raw", "name": "White Rice (Raw)", "category": "grains_breakfast", "emoji": "\U0001f35a", "unit": "g", "base_qty": 100, "default_qty": 75, "kcal": 360, "protein": 7.0, "carbs": 79.0, "fat": 0.6, "is_veg": True, "note": "Weighed before cooking"},
    {"key": "roti_chapati", "name": "Roti / Chapati (Plain)", "category": "grains_breakfast", "emoji": "\U0001fad3", "unit": "piece", "base_qty": 1, "default_qty": 2, "kcal": 105, "protein": 3.3, "carbs": 20.0, "fat": 1.0, "is_veg": True, "note": "1 medium wheat roti (~40g)"},
    {"key": "brown_bread", "name": "Brown Bread (Toasted)", "category": "grains_breakfast", "emoji": "\U0001f35e", "unit": "slice", "base_qty": 1, "default_qty": 2, "kcal": 65, "protein": 2.7, "carbs": 12.0, "fat": 0.8, "is_veg": True, "note": "1 standard slice (~25g)"},
    {"key": "multigrain_bread", "name": "Multigrain Bread", "category": "grains_breakfast", "emoji": "\U0001f35e", "unit": "slice", "base_qty": 1, "default_qty": 2, "kcal": 78, "protein": 3.6, "carbs": 13.5, "fat": 1.2, "is_veg": True, "note": "1 slice (~30g)"},
    {"key": "idli", "name": "Idli", "category": "grains_breakfast", "emoji": "\U0001f35a", "unit": "piece", "base_qty": 1, "default_qty": 3, "kcal": 58, "protein": 1.6, "carbs": 12.0, "fat": 0.2, "is_veg": True, "note": "1 medium steamed idli (~40g)"},
    {"key": "plain_dosa", "name": "Dosa (Plain)", "category": "grains_breakfast", "emoji": "\U0001fad3", "unit": "piece", "base_qty": 1, "default_qty": 2, "kcal": 145, "protein": 3.2, "carbs": 23.0, "fat": 4.2, "is_veg": True, "note": "1 medium dosa (~80g)"},
    {"key": "poha", "name": "Poha (Cooked)", "category": "grains_breakfast", "emoji": "\U0001f963", "unit": "g", "base_qty": 100, "default_qty": 150, "kcal": 130, "protein": 2.8, "carbs": 22.0, "fat": 3.5, "is_veg": True, "note": "With onions & few peanuts"},
    {"key": "upma", "name": "Upma (Suji, Cooked)", "category": "grains_breakfast", "emoji": "\U0001f963", "unit": "g", "base_qty": 100, "default_qty": 150, "kcal": 135, "protein": 3.3, "carbs": 20.5, "fat": 4.2, "is_veg": True, "note": "Vegetable suji upma"},
    {"key": "besan_chilla", "name": "Besan Chilla", "category": "grains_breakfast", "emoji": "\U0001fad3", "unit": "piece", "base_qty": 1, "default_qty": 2, "kcal": 126, "protein": 5.2, "carbs": 14.5, "fat": 5.0, "is_veg": True, "note": "1 medium chilla (~70g)"},
    {"key": "sweet_potato", "name": "Sweet Potato (Boiled)", "category": "grains_breakfast", "emoji": "\U0001f360", "unit": "g", "base_qty": 100, "default_qty": 150, "kcal": 90, "protein": 2.0, "carbs": 20.7, "fat": 0.2, "is_veg": True, "note": "Great pre-workout carb"},
    {"key": "boiled_potato", "name": "Potato (Boiled)", "category": "grains_breakfast", "emoji": "\U0001f954", "unit": "g", "base_qty": 100, "default_qty": 150, "kcal": 87, "protein": 1.9, "carbs": 20.1, "fat": 0.1, "is_veg": True, "note": "Simple energy carb"},
    {"key": "ragi_ball", "name": "Ragi Mudde / Malt", "category": "grains_breakfast", "emoji": "\U0001f963", "unit": "g", "base_qty": 100, "default_qty": 150, "kcal": 125, "protein": 2.8, "carbs": 26.5, "fat": 0.5, "is_veg": True, "note": "Cooked finger millet"},

    # --- Dals, Pulses & Soya ---
    {"key": "soya_chunks_dry", "name": "Soya Chunks (Dry)", "category": "dals_soya", "emoji": "\U0001fad8", "unit": "g", "base_qty": 100, "default_qty": 50, "kcal": 345, "protein": 52.0, "carbs": 33.0, "fat": 0.5, "is_veg": True, "note": "Weighed before boiling"},
    {"key": "soya_chunks_boiled", "name": "Soya Chunks (Boiled)", "category": "dals_soya", "emoji": "\U0001fad8", "unit": "g", "base_qty": 100, "default_qty": 150, "kcal": 120, "protein": 17.0, "carbs": 11.0, "fat": 0.3, "is_veg": True, "note": "Drained cooked weight"},
    {"key": "dal_cooked", "name": "Dal (Moong/Toor, Cooked)", "category": "dals_soya", "emoji": "\U0001f372", "unit": "g", "base_qty": 100, "default_qty": 150, "kcal": 110, "protein": 7.5, "carbs": 16.0, "fat": 2.0, "is_veg": True, "note": "1 bowl cooked tadka dal"},
    {"key": "rajma_cooked", "name": "Rajma (Cooked)", "category": "dals_soya", "emoji": "\U0001fad8", "unit": "g", "base_qty": 100, "default_qty": 150, "kcal": 127, "protein": 8.7, "carbs": 22.8, "fat": 0.5, "is_veg": True, "note": "Boiled kidney beans"},
    {"key": "chole_cooked", "name": "Chole / Kabuli Chana (Cooked)", "category": "dals_soya", "emoji": "\U0001fad8", "unit": "g", "base_qty": 100, "default_qty": 150, "kcal": 164, "protein": 8.9, "carbs": 27.4, "fat": 2.6, "is_veg": True, "note": "Boiled chickpeas"},
    {"key": "kala_chana_boiled", "name": "Kala Chana (Boiled)", "category": "dals_soya", "emoji": "\U0001fad8", "unit": "g", "base_qty": 100, "default_qty": 100, "kcal": 164, "protein": 8.9, "carbs": 27.0, "fat": 2.6, "is_veg": True, "note": "Classic desi gym snack"},
    {"key": "roasted_chana", "name": "Roasted Chana (Bhuna)", "category": "dals_soya", "emoji": "\U0001fad8", "unit": "g", "base_qty": 100, "default_qty": 40, "kcal": 369, "protein": 19.5, "carbs": 58.0, "fat": 5.5, "is_veg": True, "note": "Dry roasted gram"},
    {"key": "moong_sprouts", "name": "Moong Sprouts", "category": "dals_soya", "emoji": "\U0001f331", "unit": "g", "base_qty": 100, "default_qty": 100, "kcal": 30, "protein": 3.0, "carbs": 5.9, "fat": 0.2, "is_veg": True, "note": "Fresh raw sprouts"},
    {"key": "sattu_flour", "name": "Sattu (Roasted Gram Flour)", "category": "dals_soya", "emoji": "\U0001f964", "unit": "g", "base_qty": 100, "default_qty": 40, "kcal": 378, "protein": 21.0, "carbs": 60.0, "fat": 5.5, "is_veg": True, "note": "Great desi protein drink"},

    # --- Fruits & Vegetables ---
    {"key": "banana", "name": "Banana", "category": "fruits_veggies", "emoji": "\U0001f34c", "unit": "piece", "base_qty": 1, "default_qty": 1, "kcal": 105, "protein": 1.3, "carbs": 27.0, "fat": 0.4, "is_veg": True, "note": "1 medium banana (~118g)"},
    {"key": "apple", "name": "Apple", "category": "fruits_veggies", "emoji": "\U0001f34e", "unit": "piece", "base_qty": 1, "default_qty": 1, "kcal": 78, "protein": 0.4, "carbs": 21.0, "fat": 0.2, "is_veg": True, "note": "1 medium apple (~150g)"},
    {"key": "orange", "name": "Orange", "category": "fruits_veggies", "emoji": "\U0001f34a", "unit": "piece", "base_qty": 1, "default_qty": 1, "kcal": 62, "protein": 1.2, "carbs": 15.4, "fat": 0.2, "is_veg": True, "note": "1 medium orange (~130g)"},
    {"key": "papaya", "name": "Papaya", "category": "fruits_veggies", "emoji": "\U0001f349", "unit": "g", "base_qty": 100, "default_qty": 150, "kcal": 43, "protein": 0.5, "carbs": 10.8, "fat": 0.3, "is_veg": True, "note": "Fresh ripe cubes"},
    {"key": "dates", "name": "Dates (Khajoor)", "category": "fruits_veggies", "emoji": "\U0001f334", "unit": "piece", "base_qty": 1, "default_qty": 3, "kcal": 23, "protein": 0.2, "carbs": 6.2, "fat": 0.0, "is_veg": True, "note": "1 date (~8g) pre-workout"},
    {"key": "cucumber", "name": "Cucumber / Kheera", "category": "fruits_veggies", "emoji": "\U0001f952", "unit": "g", "base_qty": 100, "default_qty": 100, "kcal": 15, "protein": 0.7, "carbs": 3.6, "fat": 0.1, "is_veg": True, "note": "Fresh hydrating salad"},
    {"key": "carrot", "name": "Carrot / Gajar", "category": "fruits_veggies", "emoji": "\U0001f955", "unit": "g", "base_qty": 100, "default_qty": 100, "kcal": 41, "protein": 0.9, "carbs": 9.6, "fat": 0.2, "is_veg": True, "note": "Raw or steamed"},
    {"key": "vegetable_curry", "name": "Vegetable Curry / Sabzi", "category": "fruits_veggies", "emoji": "\U0001f957", "unit": "g", "base_qty": 100, "default_qty": 150, "kcal": 85, "protein": 2.2, "carbs": 9.0, "fat": 4.5, "is_veg": True, "note": "Home-style mixed veg"},
    {"key": "broccoli", "name": "Broccoli (Boiled)", "category": "fruits_veggies", "emoji": "\U0001f966", "unit": "g", "base_qty": 100, "default_qty": 100, "kcal": 35, "protein": 2.4, "carbs": 7.2, "fat": 0.4, "is_veg": True, "note": "High-fiber gym veggie"},
    {"key": "spinach_cooked", "name": "Spinach / Palak (Cooked)", "category": "fruits_veggies", "emoji": "\U0001f96c", "unit": "g", "base_qty": 100, "default_qty": 100, "kcal": 23, "protein": 3.0, "carbs": 3.8, "fat": 0.3, "is_veg": True, "note": "Iron & micronutrient rich"},
    {"key": "mixed_salad", "name": "Mixed Salad Bowl", "category": "fruits_veggies", "emoji": "\U0001f957", "unit": "g", "base_qty": 100, "default_qty": 150, "kcal": 25, "protein": 1.0, "carbs": 5.0, "fat": 0.2, "is_veg": True, "note": "Kheera, carrot, tomato, onion"},

    # --- Nuts, Seeds & Healthy Fats ---
    {"key": "peanut_butter", "name": "Peanut Butter", "category": "fats_nuts", "emoji": "\U0001f95c", "unit": "tbsp", "base_qty": 1, "default_qty": 2, "kcal": 94, "protein": 4.0, "carbs": 3.2, "fat": 8.0, "is_veg": True, "note": "1 tbsp (~16g) unsweetened"},
    {"key": "almonds", "name": "Almonds (Badam)", "category": "fats_nuts", "emoji": "\U0001f95c", "unit": "piece", "base_qty": 1, "default_qty": 10, "kcal": 7, "protein": 0.25, "carbs": 0.25, "fat": 0.6, "is_veg": True, "note": "1 almond (~1.2g)"},
    {"key": "walnuts", "name": "Walnuts (Akhrot Half)", "category": "fats_nuts", "emoji": "\U0001f95c", "unit": "piece", "base_qty": 1, "default_qty": 4, "kcal": 13, "protein": 0.3, "carbs": 0.3, "fat": 1.3, "is_veg": True, "note": "1 walnut half (~2g)"},
    {"key": "roasted_peanuts", "name": "Roasted Peanuts (Moongfali)", "category": "fats_nuts", "emoji": "\U0001f95c", "unit": "g", "base_qty": 100, "default_qty": 30, "kcal": 585, "protein": 24.4, "carbs": 21.5, "fat": 49.7, "is_veg": True, "note": "Calorie-dense bulking snack"},
    {"key": "chia_seeds", "name": "Chia Seeds", "category": "fats_nuts", "emoji": "\U0001f331", "unit": "tbsp", "base_qty": 1, "default_qty": 1, "kcal": 58, "protein": 2.0, "carbs": 5.0, "fat": 3.7, "is_veg": True, "note": "1 tbsp (~12g)"},
    {"key": "desi_ghee", "name": "Desi Ghee", "category": "fats_nuts", "emoji": "\U0001f9c8", "unit": "tsp", "base_qty": 1, "default_qty": 1, "kcal": 45, "protein": 0.0, "carbs": 0.0, "fat": 5.0, "is_veg": True, "note": "1 tsp (~5g)"},
    {"key": "honey", "name": "Honey", "category": "fats_nuts", "emoji": "\U0001f36f", "unit": "tbsp", "base_qty": 1, "default_qty": 1, "kcal": 64, "protein": 0.1, "carbs": 17.3, "fat": 0.0, "is_veg": True, "note": "1 tbsp (~21g) quick carb"},
]

INDIAN_GYM_FOOD_BY_KEY = {item["key"]: item for item in INDIAN_GYM_FOODS}
