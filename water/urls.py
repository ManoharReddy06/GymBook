"""URL routing for the Water Tracker app."""

from django.urls import path

from . import views

app_name = "water"

urlpatterns = [
    path("", views.water_tracker, name="tracker"),
    path("export-pdf/", views.export_water_history_pdf, name="export_water_history_pdf"),
]
