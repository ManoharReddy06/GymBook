"""Admin registrations for nutrition goals, custom foods, and daily food logs."""

from django.contrib import admin

from .models import CustomFoodItem, FoodLog, NutritionGoalPreference


@admin.register(NutritionGoalPreference)
class NutritionGoalPreferenceAdmin(admin.ModelAdmin):
    list_display = (
        "user",
        "daily_calories_goal",
        "daily_protein_goal_g",
        "daily_carbs_goal_g",
        "daily_fat_goal_g",
        "updated_at",
    )
    search_fields = ("user__username",)


@admin.register(CustomFoodItem)
class CustomFoodItemAdmin(admin.ModelAdmin):
    list_display = ("user", "name", "category", "unit", "base_qty", "kcal_per_base", "protein_per_base")
    list_filter = ("category", "is_veg")
    search_fields = ("user__username", "name")


@admin.register(FoodLog)
class FoodLogAdmin(admin.ModelAdmin):
    list_display = ("user", "date", "meal_slot", "food_name", "quantity", "unit", "calories", "protein_g")
    list_filter = ("date", "meal_slot", "category")
    search_fields = ("user__username", "food_name")
