"""URL routing for accounts, password reset, and authenticated landing view."""

from django.urls import path

from progress import views as progress_views

from . import views

app_name = "accounts"

urlpatterns = [
    path("", views.home, name="home"),
    path("progress/", progress_views.progress_tracking, name="progress_tracking"),
    path(
        "progress/export-pdf/",
        progress_views.export_progress_history_pdf,
        name="export_progress_history_pdf",
    ),
    path(
        "progress/photos/<int:photo_id>/download/",
        progress_views.download_progress_photo,
        name="download_progress_photo",
    ),
    path(
        "progress/entries/<int:entry_id>/download-photos/",
        progress_views.download_entry_photos,
        name="download_entry_photos",
    ),
    path(
        "progress/downloads/",
        progress_views.photo_downloads_json,
        name="photo_downloads_json",
    ),
    path(
        "progress/downloads/mark-seen/",
        progress_views.mark_photo_downloads_seen,
        name="mark_photo_downloads_seen",
    ),
    path("profile/", views.profile_update, name="profile"),
    path(
        "change-password/",
        views.CustomPasswordChangeView.as_view(),
        name="password_change",
    ),
    path("login/", views.CustomLoginView.as_view(), name="login"),
    path("register/", views.register_view, name="register"),
    path("logout/", views.CustomLogoutView.as_view(), name="logout"),
    path(
        "forgot-password/",
        views.ForgotPasswordView.as_view(),
        name="password_reset",
    ),
    path(
        "forgot-password/sent/",
        views.ForgotPasswordDoneView.as_view(),
        name="password_reset_done",
    ),
    path(
        "reset/<uidb64>/<token>/",
        views.ForgotPasswordConfirmView.as_view(),
        name="password_reset_confirm",
    ),
    path(
        "reset/complete/",
        views.ForgotPasswordCompleteView.as_view(),
        name="password_reset_complete",
    ),
]
