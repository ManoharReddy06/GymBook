"""Template context processor exposing a user's progress photo download history."""

from .models import ProgressPhotoDownload


def photo_download_history(request):
    """Attach recent photo download history, total count, and unread badge count."""
    user = getattr(request, "user", None)
    if not user or not user.is_authenticated:
        return {
            "photo_downloads": [],
            "photo_downloads_count": 0,
            "photo_downloads_unread_count": 0,
        }

    qs = ProgressPhotoDownload.objects.filter(user=user)
    return {
        "photo_downloads_count": qs.count(),
        "photo_downloads_unread_count": qs.filter(is_seen=False).count(),
        "photo_downloads": [item.to_payload() for item in qs[:25]],
    }
