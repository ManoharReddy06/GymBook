"""URL routing for Workout Tracking and Workout History."""

from django.urls import path

from . import views

app_name = "workouts"

urlpatterns = [
    path("", views.workout_tracking, name="workout_tracking"),
    path("history/", views.workout_history, name="workout_history"),
    path("history/export-pdf/", views.export_workout_history_pdf, name="export_workout_history_pdf"),
]
