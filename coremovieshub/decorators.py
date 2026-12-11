from functools import wraps
from urllib.parse import urlencode

from django.conf import settings
from django.shortcuts import redirect
from django.urls import reverse


def content_access_required(view_func):
    """Require the user's explicit MoviesHub media-delivery consent."""

    @wraps(view_func)
    def _wrapped_view(request, *args, **kwargs):
        current_version = getattr(settings, "CONTENT_ACCESS_CONSENT_VERSION", "1")
        has_current_consent = (
            getattr(request.user, "content_access_consent", False)
            and getattr(request.user, "content_access_consent_version", "") == current_version
        )
        if not has_current_consent:
            consent_url = reverse("content_access_consent")
            query = urlencode({"next": request.get_full_path()})
            return redirect(f"{consent_url}?{query}")
        return view_func(request, *args, **kwargs)

    return _wrapped_view
