"""Models for progress check-in plans, body measurements, and progress photos."""

import calendar
from datetime import date, timedelta
from decimal import Decimal

from django.conf import settings
from django.db import models
from django.utils import timezone

from workouts.constants import DAY_NAME_BY_INDEX, DAYS_OF_WEEK
from workouts.models import format_decimal_clean

MEASUREMENT_SPECS = [
    {"field": "chest_size", "label": "Chest", "placeholder_in": "40", "placeholder_cm": "102"},
    {"field": "biceps_size", "label": "Biceps", "placeholder_in": "15", "placeholder_cm": "38"},
    {"field": "waist_size", "label": "Waist", "placeholder_in": "32", "placeholder_cm": "81"},
    {"field": "thigh_size", "label": "Thigh", "placeholder_in": "23", "placeholder_cm": "58"},
    {"field": "calf_size", "label": "Calf Muscle", "placeholder_in": "15", "placeholder_cm": "38"},
]


def ordinal_day(day: int) -> str:
    """Format a day of month (1-31) with its English ordinal suffix."""
    if 11 <= (day % 100) <= 13:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(day % 10, "th")
    return f"{day}{suffix}"


def _bmi_category(bmi_value: Decimal) -> str:
    """Return standard adult BMI classification label for a BMI value."""
    if bmi_value < Decimal("18.5"):
        return "Underweight"
    if bmi_value < Decimal("25"):
        return "Normal"
    if bmi_value < Decimal("30"):
        return "Overweight"
    return "Obese"


def compute_bmi(weight_kg: Decimal | None, height_cm: Decimal | None) -> dict[str, str] | None:
    """Compute BMI and classification label from weight (kg) and height (cm)."""
    if weight_kg is None or height_cm is None or height_cm <= Decimal("0"):
        return None
    height_m = Decimal(height_cm) / Decimal("100")
    bmi_val = (Decimal(weight_kg) / (height_m * height_m)).quantize(Decimal("0.1"))
    return {
        "value": f"{bmi_val}",
        "category": _bmi_category(bmi_val),
    }


def format_feet_inches(height_cm: Decimal | None) -> str:
    """Format centimeters as feet and inches (e.g., 178 cm -> 5'10\")."""
    if height_cm is None or height_cm <= Decimal("0"):
        return ""
    total_inches = int(round(float(height_cm) / 2.54))
    feet, inches = divmod(total_inches, 12)
    return f"{feet}'{inches}\""


def compute_bmi_weight_ranges(height_cm: Decimal | None) -> dict[str, str] | None:
    """Compute height-specific BMI weight brackets in kg from 18.5 to 30+ BMI."""
    if height_cm is None or height_cm <= Decimal("0"):
        return None
    height_m = Decimal(height_cm) / Decimal("100")
    h_sq = height_m * height_m
    healthy_min = (Decimal("18.5") * h_sq).quantize(Decimal("0.1"))
    healthy_max = (Decimal("24.9") * h_sq).quantize(Decimal("0.1"))
    overweight_min = (Decimal("25.0") * h_sq).quantize(Decimal("0.1"))
    overweight_max = (Decimal("29.9") * h_sq).quantize(Decimal("0.1"))
    obese_min = (Decimal("30.0") * h_sq).quantize(Decimal("0.1"))

    h_min_s = format_decimal_clean(healthy_min)
    h_max_s = format_decimal_clean(healthy_max)
    ow_min_s = format_decimal_clean(overweight_min)
    ow_max_s = format_decimal_clean(overweight_max)
    ob_min_s = format_decimal_clean(obese_min)

    return {
        "height_cm": format_decimal_clean(height_cm),
        "height_ft_in": format_feet_inches(height_cm),
        "healthy_range_text": f"{h_min_s} – {h_max_s} kg",
        "underweight_cutoff_text": f"Below {h_min_s} kg",
        "overweight_range_text": f"{ow_min_s} – {ow_max_s} kg",
        "obese_cutoff_text": f"{ob_min_s} kg & above",
    }


def compute_target_status(
    goal_type: str,
    weight_kg: Decimal | None,
    target_weight_kg: Decimal | None,
    starting_weight_kg: Decimal | None = None,
) -> dict | None:
    """Compute remaining weight delta, banner message, and goal progress percentage."""
    if weight_kg is None or target_weight_kg is None:
        return None

    is_cut = goal_type == "cut"
    if is_cut:
        remaining = weight_kg - target_weight_kg
        action_verb = "lose"
        sign_prefix = "-"
    else:
        remaining = target_weight_kg - weight_kg
        action_verb = "gain"
        sign_prefix = "+"

    target_clean = format_decimal_clean(target_weight_kg)
    if remaining > Decimal("0"):
        rem_clean = format_decimal_clean(remaining)
        badge_text = f"{sign_prefix}{rem_clean} kg to target"
        banner_text = f"{sign_prefix}{rem_clean} kg more to {action_verb} to target ({target_clean} kg)"
        reached = False
        trend = "down" if is_cut else "up"
    else:
        overshoot = abs(remaining)
        if overshoot == Decimal("0"):
            badge_text = "Target reached"
            banner_text = f"Target reached ({target_clean} kg)"
        else:
            over_clean = format_decimal_clean(overshoot)
            over_sign = "-" if is_cut else "+"
            badge_text = f"Target reached ({over_sign}{over_clean} kg)"
            banner_text = f"Target reached ({over_sign}{over_clean} kg past {target_clean} kg)"
        reached = True
        trend = "reached"

    progress_pct: int | None = None
    change_since_start_text = ""
    if starting_weight_kg is not None:
        delta_from_start = weight_kg - starting_weight_kg
        if delta_from_start > Decimal("0"):
            change_since_start_text = f"+{format_decimal_clean(delta_from_start)} kg gained since start"
        elif delta_from_start < Decimal("0"):
            change_since_start_text = f"-{format_decimal_clean(abs(delta_from_start))} kg lost since start"
        else:
            change_since_start_text = "At starting weight"

        total_span = (
            (starting_weight_kg - target_weight_kg)
            if is_cut
            else (target_weight_kg - starting_weight_kg)
        )
        if total_span > Decimal("0"):
            gained_towards_goal = (
                (starting_weight_kg - weight_kg)
                if is_cut
                else (weight_kg - starting_weight_kg)
            )
            raw_pct = int(((gained_towards_goal / total_span) * Decimal("100")).quantize(Decimal("1")))
            progress_pct = max(0, min(100, raw_pct))
        elif reached:
            progress_pct = 100

    return {
        "badge_text": badge_text,
        "banner_text": banner_text,
        "reached": reached,
        "trend": trend,
        "progress_pct": progress_pct,
        "change_since_start_text": change_since_start_text,
    }


def _clamped_month_date(year: int, month: int, target_day: int) -> date:
    """Return a valid calendar date in the given month, clamping day to month length."""
    max_day = calendar.monthrange(year, month)[1]
    return date(year, month, min(target_day, max_day))


class ProgressPlanPreference(models.Model):
    """Stores a user's progress goal (bulk/cut), target weights, height, and schedule."""

    GOAL_BULK = "bulk"
    GOAL_CUT = "cut"
    GOAL_CHOICES = [
        (GOAL_BULK, "Bulk (Weight Gain)"),
        (GOAL_CUT, "Cut (Weight Loss)"),
    ]

    FREQUENCY_DAILY = "daily"
    FREQUENCY_WEEKLY = "weekly"
    FREQUENCY_MONTHLY = "monthly"
    FREQUENCY_CHOICES = [
        (FREQUENCY_DAILY, "Every Day"),
        (FREQUENCY_WEEKLY, "Weekly"),
        (FREQUENCY_MONTHLY, "Monthly"),
    ]

    UNIT_INCHES = "in"
    UNIT_CM = "cm"
    UNIT_CHOICES = [
        (UNIT_INCHES, "Inches (in)"),
        (UNIT_CM, "Centimeters (cm)"),
    ]

    DAY_CHOICES = [(day["index"], day["name"]) for day in DAYS_OF_WEEK]

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="progress_plan_preference",
    )
    goal_type = models.CharField(
        max_length=16,
        choices=GOAL_CHOICES,
        default=GOAL_BULK,
    )
    starting_weight_kg = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        null=True,
        blank=True,
    )
    target_weight_kg = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        null=True,
        blank=True,
    )
    height_cm = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        null=True,
        blank=True,
    )
    frequency = models.CharField(
        max_length=16,
        choices=FREQUENCY_CHOICES,
        default=FREQUENCY_WEEKLY,
    )
    weekly_day = models.PositiveSmallIntegerField(choices=DAY_CHOICES, default=5)
    monthly_day = models.PositiveSmallIntegerField(default=1)
    measurement_unit = models.CharField(
        max_length=4,
        choices=UNIT_CHOICES,
        default=UNIT_INCHES,
    )
    setup_completed = models.BooleanField(default=False)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.user.username} progress plan ({self.summary_text()})"

    def summary_text(self) -> str:
        """Return a concise human-readable description of the progress cadence."""
        if self.frequency == self.FREQUENCY_DAILY:
            return "Every Day"
        if self.frequency == self.FREQUENCY_WEEKLY:
            day_name = DAY_NAME_BY_INDEX.get(self.weekly_day, "Saturday")
            return f"Weekly • Every {day_name}"
        return f"Monthly • Every {ordinal_day(self.monthly_day)} of the month"

    def next_checkin_date(self, reference_date: date | None = None) -> date:
        """Compute the next scheduled check-in date on or after reference_date."""
        today = reference_date or timezone.localdate()
        if self.frequency == self.FREQUENCY_DAILY:
            return today
        if self.frequency == self.FREQUENCY_WEEKLY:
            days_ahead = (self.weekly_day - today.weekday()) % 7
            return today + timedelta(days=days_ahead)

        candidate = _clamped_month_date(today.year, today.month, self.monthly_day)
        if candidate < today:
            next_year = today.year + (today.month // 12)
            next_month = (today.month % 12) + 1
            candidate = _clamped_month_date(next_year, next_month, self.monthly_day)
        return candidate

    def is_due_on(self, target_date: date) -> bool:
        """Return True when target_date matches this plan's scheduled check-in cadence."""
        if self.frequency == self.FREQUENCY_DAILY:
            return True
        if self.frequency == self.FREQUENCY_WEEKLY:
            return target_date.weekday() == self.weekly_day
        return _clamped_month_date(target_date.year, target_date.month, self.monthly_day) == target_date


class ProgressEntry(models.Model):
    """Stores body measurements logged for a user on a specific calendar date."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="progress_entries",
    )
    date = models.DateField(db_index=True)
    weight_kg = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    height_cm = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    measurement_unit = models.CharField(
        max_length=4,
        choices=ProgressPlanPreference.UNIT_CHOICES,
        default=ProgressPlanPreference.UNIT_INCHES,
    )
    chest_size = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    biceps_size = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    waist_size = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    thigh_size = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    calf_size = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    notes = models.CharField(max_length=240, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["user", "date"],
                name="unique_user_progress_entry_date",
            )
        ]
        ordering = ["-date", "-updated_at"]

    def __str__(self):
        return f"{self.user.username} progress ({self.date.isoformat()})"

    def details_list(
        self,
        fallback_height_cm: Decimal | None = None,
        goal_type: str | None = None,
        target_weight_kg: Decimal | None = None,
    ) -> list[dict[str, str]]:
        """Build ordered non-empty measurement badges for history cards."""
        items: list[dict[str, str]] = []
        if self.weight_kg is not None:
            items.append({"label": "Weight", "value": f"{format_decimal_clean(self.weight_kg)} kg"})
        if self.height_cm is not None:
            items.append({"label": "Height", "value": f"{format_decimal_clean(self.height_cm)} cm"})

        effective_height = self.height_cm if self.height_cm is not None else fallback_height_cm
        bmi_info = compute_bmi(self.weight_kg, effective_height)
        if bmi_info:
            items.append(
                {
                    "label": "BMI",
                    "value": f"{bmi_info['value']} ({bmi_info['category']})",
                }
            )

        if goal_type and target_weight_kg is not None and self.weight_kg is not None:
            target_info = compute_target_status(goal_type, self.weight_kg, target_weight_kg)
            if target_info:
                items.append({"label": "To Target", "value": target_info["badge_text"]})

        for spec in MEASUREMENT_SPECS:
            raw_val = getattr(self, spec["field"])
            if raw_val is not None:
                items.append(
                    {
                        "label": spec["label"],
                        "value": f"{format_decimal_clean(raw_val)} {self.measurement_unit}",
                    }
                )
        return items


class ProgressPhoto(models.Model):
    """Stores a progress check-in image linked to a user's dated ProgressEntry."""

    entry = models.ForeignKey(
        ProgressEntry,
        on_delete=models.CASCADE,
        related_name="photos",
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="progress_photos",
    )
    image = models.ImageField(upload_to="progress_photos/%Y/%m/")
    caption = models.CharField(max_length=80, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "id"]

    def __str__(self):
        return f"{self.user.username} photo ({self.entry.date.isoformat()})"


class ProgressGoalMilestone(models.Model):
    """Records a completed weight goal milestone before advancing to a new target."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="progress_milestones",
    )
    goal_type = models.CharField(
        max_length=16,
        choices=ProgressPlanPreference.GOAL_CHOICES,
        default=ProgressPlanPreference.GOAL_BULK,
    )
    starting_weight_kg = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        null=True,
        blank=True,
    )
    target_weight_kg = models.DecimalField(max_digits=5, decimal_places=2)
    achieved_weight_kg = models.DecimalField(max_digits=5, decimal_places=2)
    achieved_date = models.DateField(default=timezone.localdate)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-achieved_date", "-created_at"]

    def __str__(self):
        return (
            f"{self.user.username} reached {format_decimal_clean(self.target_weight_kg)} kg "
            f"({self.get_goal_type_display()})"
        )

    def badge_label(self) -> str:
        """Format a concise milestone badge showing starting -> target achieved."""
        target_str = format_decimal_clean(self.target_weight_kg)
        achieved_str = format_decimal_clean(self.achieved_weight_kg)
        mode_short = "Cut" if self.goal_type == ProgressPlanPreference.GOAL_CUT else "Bulk"
        if self.starting_weight_kg is not None:
            start_str = format_decimal_clean(self.starting_weight_kg)
            return f"{mode_short}: {start_str} \u2192 {target_str} kg (Reached at {achieved_str} kg)"
        return f"{mode_short} Target {target_str} kg (Reached at {achieved_str} kg)"


class ProgressPhotoDownload(models.Model):
    """Logs each single or batch progress photo download for a user's top download history."""

    TYPE_SINGLE = "single"
    TYPE_BUNCH = "bunch"
    TYPE_CHOICES = [
        (TYPE_SINGLE, "Single Photo"),
        (TYPE_BUNCH, "Bunch (ZIP)"),
    ]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="photo_downloads",
    )
    download_type = models.CharField(
        max_length=16,
        choices=TYPE_CHOICES,
        default=TYPE_SINGLE,
    )
    entry_date = models.DateField(null=True, blank=True)
    label = models.CharField(max_length=140)
    photo_count = models.PositiveSmallIntegerField(default=1)
    is_seen = models.BooleanField(default=False, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]

    def __str__(self):
        return f"{self.user.username} downloaded {self.label}"

    def to_payload(self) -> dict[str, str | int]:
        """Serialize download record cleanly for template rendering and live JSON refresh."""
        local_dt = timezone.localtime(self.created_at)
        return {
            "id": self.id,
            "download_type": self.download_type,
            "type_label": "ZIP" if self.download_type == self.TYPE_BUNCH else "Single",
            "entry_date_display": self.entry_date.strftime("%b %d, %Y") if self.entry_date else "",
            "label": self.label,
            "photo_count": self.photo_count,
            "downloaded_at_display": local_dt.strftime("%b %d, %Y, %I:%M %p"),
        }
