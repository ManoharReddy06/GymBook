"""Admin registrations for workout splits, overrides, and logged workout sets."""

from django.contrib import admin

from .models import (
    WorkoutDateOverride,
    WorkoutLog,
    WorkoutPlanPreference,
    WorkoutSet,
    WorkoutSplit,
)


@admin.register(WorkoutPlanPreference)
class WorkoutPlanPreferenceAdmin(admin.ModelAdmin):
    list_display = ("user", "setup_completed", "updated_at")
    search_fields = ("user__username", "user__email")


@admin.register(WorkoutSplit)
class WorkoutSplitAdmin(admin.ModelAdmin):
    list_display = ("user", "day_of_week", "custom_note", "updated_at")
    list_filter = ("day_of_week",)
    search_fields = ("user__username", "custom_note")


@admin.register(WorkoutDateOverride)
class WorkoutDateOverrideAdmin(admin.ModelAdmin):
    list_display = ("user", "date", "custom_note", "updated_at")
    list_filter = ("date",)
    search_fields = ("user__username", "custom_note")


class WorkoutSetInline(admin.TabularInline):
    model = WorkoutSet
    extra = 0


@admin.register(WorkoutLog)
class WorkoutLogAdmin(admin.ModelAdmin):
    list_display = ("user", "date", "category_key", "variation_name", "duration_minutes", "updated_at")
    list_filter = ("date", "category_key")
    search_fields = ("user__username", "variation_name")
    inlines = [WorkoutSetInline]
