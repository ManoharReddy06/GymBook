"""URL routing for the Diet & Calories Tracker app."""

from django.urls import path

from . import views

app_name = "nutrition"

urlpatterns = [
    path("", views.diet_tracker, name="tracker"),
    path("export-pdf/", views.export_diet_history_pdf, name="export_diet_history_pdf"),
]
