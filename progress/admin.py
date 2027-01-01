"""Admin registrations for progress check-in plans, measurements, and photos."""

from django.contrib import admin

from .models import (
    ProgressEntry,
    ProgressGoalMilestone,
    ProgressPhoto,
    ProgressPhotoDownload,
    ProgressPlanPreference,
)


@admin.register(ProgressPlanPreference)
class ProgressPlanPreferenceAdmin(admin.ModelAdmin):
    list_display = (
        "user",
        "goal_type",
        "starting_weight_kg",
        "target_weight_kg",
        "height_cm",
        "frequency",
        "weekly_day",
        "monthly_day",
        "setup_completed",
        "updated_at",
    )
    list_filter = ("goal_type", "frequency", "setup_completed")
    search_fields = ("user__username", "user__email")


class ProgressPhotoInline(admin.TabularInline):
    model = ProgressPhoto
    extra = 0


@admin.register(ProgressEntry)
class ProgressEntryAdmin(admin.ModelAdmin):
    list_display = ("user", "date", "weight_kg", "height_cm", "measurement_unit", "updated_at")
    list_filter = ("date", "measurement_unit")
    search_fields = ("user__username", "notes")
    inlines = [ProgressPhotoInline]


@admin.register(ProgressPhoto)
class ProgressPhotoAdmin(admin.ModelAdmin):
    list_display = ("user", "entry", "caption", "created_at")
    list_filter = ("created_at",)
    search_fields = ("user__username", "caption")


@admin.register(ProgressGoalMilestone)
class ProgressGoalMilestoneAdmin(admin.ModelAdmin):
    list_display = (
        "user",
        "goal_type",
        "starting_weight_kg",
        "target_weight_kg",
        "achieved_weight_kg",
        "achieved_date",
    )
    list_filter = ("goal_type", "achieved_date")
    search_fields = ("user__username",)


@admin.register(ProgressPhotoDownload)
class ProgressPhotoDownloadAdmin(admin.ModelAdmin):
    list_display = (
        "user",
        "label",
        "download_type",
        "photo_count",
        "entry_date",
        "created_at",
    )
    list_filter = ("download_type", "entry_date", "created_at")
    search_fields = ("user__username", "label")
