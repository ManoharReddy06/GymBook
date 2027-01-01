"""Models for workout splits, single-day overrides, and logged exercise sets."""

from decimal import Decimal

from django.conf import settings
from django.db import models

from .constants import (
    DAYS_OF_WEEK,
    SKIPPED_KEY,
    SKIPPED_OPTION,
    SPLIT_OPTION_BY_KEY,
    VARIATION_LOOKUP,
)


def format_decimal_clean(value):
    """Format a Decimal without trailing fractional zeroes."""
    text = f"{Decimal(value):.2f}".rstrip("0").rstrip(".")
    return text or "0"


def format_split_items(selected_splits, custom_note=""):
    """Build display-ready split badges from stored split keys and custom note."""
    items = []
    for key in selected_splits or []:
        option = SKIPPED_OPTION if key == SKIPPED_KEY else SPLIT_OPTION_BY_KEY.get(key)
        if option:
            items.append(
                {
                    "key": option["key"],
                    "label": option["label"],
                    "emoji": option["emoji"],
                    "text": f"{option['emoji']} {option['label']}",
                }
            )
    if custom_note:
        items.append(
            {
                "key": "custom",
                "label": custom_note,
                "emoji": "\u270f\ufe0f",
                "text": custom_note,
            }
        )
    return items


class WorkoutPlanPreference(models.Model):
    """Tracks whether a user has completed their initial weekly workout split setup."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="workout_plan_preference",
    )
    setup_completed = models.BooleanField(default=False)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        status = "completed" if self.setup_completed else "pending"
        return f"{self.user.username} workout plan ({status})"


class WorkoutSplit(models.Model):
    """Stores selected muscle-group splits for a specific weekday per user."""

    DAY_CHOICES = [(day["index"], day["name"]) for day in DAYS_OF_WEEK]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="workout_splits",
    )
    day_of_week = models.PositiveSmallIntegerField(choices=DAY_CHOICES)
    selected_splits = models.JSONField(default=list)
    custom_note = models.CharField(max_length=80, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["user", "day_of_week"],
                name="unique_user_day_split",
            )
        ]
        ordering = ["day_of_week"]

    def __str__(self):
        return f"{self.user.username} - {self.get_day_of_week_display()}"

    def display_items(self):
        """Return display-ready split badges with emoji and label."""
        return format_split_items(self.selected_splits, self.custom_note)

    def summary_text(self):
        """Return a concise comma-separated summary for top-bar display."""
        return ", ".join(item["text"] for item in self.display_items())


class WorkoutDateOverride(models.Model):
    """Stores a single-date workout split change without altering the weekly plan."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="workout_date_overrides",
    )
    date = models.DateField()
    selected_splits = models.JSONField(default=list)
    custom_note = models.CharField(max_length=80, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["user", "date"],
                name="unique_user_date_override",
            )
        ]
        ordering = ["-date"]

    def __str__(self):
        return f"{self.user.username} override on {self.date.isoformat()}"

    def display_items(self):
        """Return display-ready split badges with emoji and label."""
        return format_split_items(self.selected_splits, self.custom_note)

    def summary_text(self):
        """Return a concise comma-separated summary for date banner display."""
        return ", ".join(item["text"] for item in self.display_items())


class WorkoutLog(models.Model):
    """Stores a logged exercise variation session for a specific user and date."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="workout_logs",
    )
    date = models.DateField(db_index=True)
    category_key = models.CharField(max_length=32)
    variation_name = models.CharField(max_length=120)
    duration_minutes = models.PositiveSmallIntegerField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["user", "date", "category_key", "variation_name"],
                name="unique_user_date_variation_log",
            )
        ]
        ordering = ["-date", "created_at"]

    def __str__(self):
        return f"{self.user.username} - {self.variation_name} ({self.date.isoformat()})"

    @property
    def metadata(self):
        """Return category/variation emoji and tracking mode metadata from the catalog."""
        return VARIATION_LOOKUP.get(
            (self.category_key, self.variation_name),
            {
                "category_label": self.category_key.title(),
                "category_emoji": "\U0001f3cb\ufe0f",
                "emoji": "\U0001f4aa",
                "tag": "",
                "tracking_mode": "cardio" if self.category_key == "cardio" else "weighted",
                "optional_weight": False,
            },
        )

    @property
    def is_cardio(self):
        """Return True when this log represents a timed cardio session."""
        return self.duration_minutes is not None or (
            self.metadata.get("tracking_mode") == "cardio"
        )

    def total_volume(self):
        """Calculate total weight x reps volume across all sets."""
        return sum((entry.weight_kg * entry.reps for entry in self.sets.all()), Decimal("0"))

    def total_volume_display(self):
        """Return formatted total volume string without trailing zeroes."""
        return format_decimal_clean(self.total_volume())


class WorkoutSet(models.Model):
    """Stores weight (kg) and repetition count for a single set within a WorkoutLog."""

    workout_log = models.ForeignKey(
        WorkoutLog,
        on_delete=models.CASCADE,
        related_name="sets",
    )
    set_number = models.PositiveSmallIntegerField()
    weight_kg = models.DecimalField(max_digits=6, decimal_places=2)
    reps = models.PositiveSmallIntegerField()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["workout_log", "set_number"],
                name="unique_log_set_number",
            )
        ]
        ordering = ["set_number"]

    def __str__(self):
        return (
            f"{self.workout_log.variation_name} Set {self.set_number}: "
            f"{self.weight_display()} kg x {self.reps}"
        )

    def weight_display(self):
        """Return formatted weight in kg without unnecessary trailing decimals."""
        return format_decimal_clean(self.weight_kg)
