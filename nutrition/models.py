"""Models for daily calorie/protein goals, custom foods, and meal-time food logs."""

from decimal import Decimal

from django.conf import settings
from django.db import models

from workouts.models import format_decimal_clean

from .constants import MEAL_SLOT_BY_KEY, MEAL_SLOT_CHOICES

DEFAULT_CALORIES_GOAL = 2400
DEFAULT_PROTEIN_GOAL_G = 120
DEFAULT_CARBS_GOAL_G = 260
DEFAULT_FAT_GOAL_G = 70


class NutritionGoalPreference(models.Model):
    """Stores a user's daily calorie and macro targets."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="nutrition_goal_preference",
    )
    daily_calories_goal = models.PositiveIntegerField(default=DEFAULT_CALORIES_GOAL)
    daily_protein_goal_g = models.PositiveIntegerField(default=DEFAULT_PROTEIN_GOAL_G)
    daily_carbs_goal_g = models.PositiveIntegerField(default=DEFAULT_CARBS_GOAL_G)
    daily_fat_goal_g = models.PositiveIntegerField(default=DEFAULT_FAT_GOAL_G)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return (
            f"{self.user.username} diet goal "
            f"({self.daily_calories_goal} kcal / {self.daily_protein_goal_g}g protein)"
        )


class CustomFoodItem(models.Model):
    """User-saved custom food, imported food, or per-user override/hide for a built-in food."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="custom_food_items",
    )
    base_key = models.CharField(max_length=64, blank=True, default="", db_index=True)
    is_hidden = models.BooleanField(default=False)
    name = models.CharField(max_length=80)
    category = models.CharField(max_length=24, default="grains_breakfast")
    emoji = models.CharField(max_length=16, blank=True, default="\U0001f37d\ufe0f")
    unit = models.CharField(max_length=12, default="g")
    base_qty = models.DecimalField(max_digits=6, decimal_places=1, default=Decimal("100"))
    kcal_per_base = models.DecimalField(max_digits=7, decimal_places=1, null=True, blank=True)
    protein_per_base = models.DecimalField(max_digits=6, decimal_places=1, null=True, blank=True)
    carbs_per_base = models.DecimalField(max_digits=6, decimal_places=1, null=True, blank=True)
    fat_per_base = models.DecimalField(max_digits=6, decimal_places=1, null=True, blank=True)
    is_veg = models.BooleanField(default=True)
    note = models.CharField(max_length=120, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "base_key"],
                condition=~models.Q(base_key=""),
                name="uniq_user_food_base_key",
            )
        ]

    def __str__(self):
        prefix = "override" if self.base_key else "custom"
        return f"{self.user.username} {prefix} food: {self.name}"

    @property
    def effective_key(self) -> str:
        return self.base_key if self.base_key else f"custom_{self.id}"

    @property
    def needs_nutrition(self) -> bool:
        return self.kcal_per_base is None or self.protein_per_base is None

    def as_card_dict(self) -> dict:
        unit_str = self.unit
        default_qty = (
            1
            if unit_str in {"piece", "slice", "scoop", "tbsp", "tsp"}
            else float(self.base_qty)
        )
        if default_qty == int(default_qty):
            default_qty = int(default_qty)
        is_override = bool(self.base_key)
        note_text = self.note.strip()
        if not note_text:
            base_str = format_decimal_clean(self.base_qty)
            if is_override:
                note_text = f"Edited • per {base_str} {unit_str}"
            elif self.needs_nutrition:
                note_text = f"Imported • add nutrition details"
            else:
                note_text = f"Custom food • per {base_str} {unit_str}"
        return {
            "key": self.effective_key,
            "custom_id": self.id,
            "base_key": self.base_key,
            "is_override": is_override,
            "is_custom": not is_override,
            "name": self.name,
            "category": self.category,
            "emoji": self.emoji or "\U0001f37d\ufe0f",
            "unit": unit_str,
            "base_qty": float(self.base_qty),
            "default_qty": default_qty,
            "kcal": float(self.kcal_per_base) if self.kcal_per_base is not None else None,
            "protein": float(self.protein_per_base) if self.protein_per_base is not None else None,
            "carbs": float(self.carbs_per_base) if self.carbs_per_base is not None else None,
            "fat": float(self.fat_per_base) if self.fat_per_base is not None else None,
            "needs_nutrition": self.needs_nutrition,
            "is_veg": self.is_veg,
            "note": note_text,
        }


class FoodLog(models.Model):
    """Records a consumed food item with quantity, meal time slot, and computed macros."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="food_logs",
    )
    date = models.DateField(db_index=True)
    meal_slot = models.CharField(max_length=24, choices=MEAL_SLOT_CHOICES, default="breakfast")
    food_key = models.CharField(max_length=64)
    food_name = models.CharField(max_length=100)
    category = models.CharField(max_length=24, default="grains_breakfast")
    quantity = models.DecimalField(max_digits=7, decimal_places=2)
    unit = models.CharField(max_length=12, default="g")
    calories = models.DecimalField(max_digits=7, decimal_places=1, default=Decimal("0"))
    protein_g = models.DecimalField(max_digits=6, decimal_places=1, default=Decimal("0"))
    carbs_g = models.DecimalField(max_digits=6, decimal_places=1, default=Decimal("0"))
    fat_g = models.DecimalField(max_digits=6, decimal_places=1, default=Decimal("0"))
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-date", "created_at", "id"]

    def __str__(self):
        return f"{self.user.username} - {self.food_name} ({self.date.isoformat()})"

    @property
    def meal_slot_label(self) -> str:
        return MEAL_SLOT_BY_KEY.get(self.meal_slot, {}).get("label", self.meal_slot.title())

    @property
    def quantity_display(self) -> str:
        qty_str = format_decimal_clean(self.quantity)
        if self.unit == "piece":
            return f"{qty_str} pc" if self.quantity == Decimal("1") else f"{qty_str} pcs"
        if self.unit == "slice":
            return f"{qty_str} slice" if self.quantity == Decimal("1") else f"{qty_str} slices"
        if self.unit == "scoop":
            return f"{qty_str} scoop" if self.quantity == Decimal("1") else f"{qty_str} scoops"
        return f"{qty_str} {self.unit}"
