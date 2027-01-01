"""URL configuration for gymtracker project."""

from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

from accounts.views import health_check

urlpatterns = [
    path("admin/", admin.site.urls),
    path("health/", health_check, name="health_check"),
    path("analytics/", include("analytics.urls")),
    path("workouts/", include("workouts.urls")),
    path("water/", include("water.urls")),
    path("diet/", include("nutrition.urls")),
    path("", include("accounts.urls")),
]

if settings.DEBUG and not settings.USE_CLOUDINARY:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
