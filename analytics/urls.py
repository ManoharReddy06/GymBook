"""URL routing for Analytics charts and progression overview."""

from django.urls import path

from . import views

app_name = "analytics"

urlpatterns = [
    path("", views.analytics_dashboard, name="dashboard"),
]
