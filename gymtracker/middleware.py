"""Middleware activating the user's device/browser timezone from cookie."""

from urllib.parse import unquote
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from django.utils import timezone


class UserTimezoneMiddleware:
    """Activate a validated IANA timezone stored in the `gymbook_tz` cookie."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        raw_tz = (request.COOKIES.get("gymbook_tz") or "").strip()
        activated = False
        if raw_tz:
            tz_name = unquote(raw_tz).strip()
            try:
                timezone.activate(ZoneInfo(tz_name))
                activated = True
            except (ZoneInfoNotFoundError, ValueError):
                pass
        try:
            return self.get_response(request)
        finally:
            if activated:
                timezone.deactivate()
