"""Admin registrations for water goal preferences and daily intake logs."""

from django.contrib import admin

from .models import WaterGoalPreference, WaterLog


@admin.register(WaterGoalPreference)
class WaterGoalPreferenceAdmin(admin.ModelAdmin):
    list_display = ("user", "daily_goal_ml", "updated_at")
    search_fields = ("user__username",)


@admin.register(WaterLog)
class WaterLogAdmin(admin.ModelAdmin):
    list_display = ("user", "date", "amount_ml", "container_label", "created_at")
    list_filter = ("date", "container_key")
    search_fields = ("user__username", "container_label")
