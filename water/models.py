"""Models for daily water intake goals and container drink logs."""

from decimal import Decimal

from django.conf import settings
from django.db import models

from workouts.models import format_decimal_clean

DEFAULT_DAILY_WATER_GOAL_ML = 3000


def format_water_volume(amount_ml: int) -> str:
    """Format milliliters cleanly (e.g., 200 -> '200 ml', 1200 -> '1.2 L', 1000 -> '1 L')."""
    if amount_ml >= 1000:
        liters = (Decimal(amount_ml) / Decimal("1000")).quantize(Decimal("0.01"))
        return f"{format_decimal_clean(liters)} L"
    return f"{int(amount_ml)} ml"


class WaterGoalPreference(models.Model):
    """Stores a user's daily hydration goal in milliliters."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="water_goal_preference",
    )
    daily_goal_ml = models.PositiveIntegerField(default=DEFAULT_DAILY_WATER_GOAL_ML)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.user.username} water goal ({format_water_volume(self.daily_goal_ml)})"

    @property
    def goal_display(self) -> str:
        return format_water_volume(self.daily_goal_ml)


class WaterLog(models.Model):
    """Records a single water drink entry on a calendar date."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="water_logs",
    )
    date = models.DateField(db_index=True)
    amount_ml = models.PositiveIntegerField()
    container_key = models.CharField(max_length=24, default="200ml")
    container_label = models.CharField(max_length=48, default="200 ml Glass")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-date", "-created_at", "-id"]

    def __str__(self):
        return f"{self.user.username} - {format_water_volume(self.amount_ml)} ({self.date.isoformat()})"

    @property
    def volume_display(self) -> str:
        return format_water_volume(self.amount_ml)
