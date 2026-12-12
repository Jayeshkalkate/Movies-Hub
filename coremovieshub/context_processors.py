"""Small global values used by the shared site navigation."""

from django.conf import settings


def site_navigation(request):
    query = ""
    category = ""
    if request is not None:
        query = (request.GET.get("q") or "").strip()
        category = (request.GET.get("category") or "").strip()
    return {
        "search_query": query,
        "selected_category": category,
        "sceneseek_url": getattr(
            settings, "SCENESEEK_BASE_URL", "https://sceneseek-web.onrender.com"
        ),
        "telegram_channel_url": getattr(settings, "TELEGRAM_CHANNEL_URL", ""),
        "telegram_bot_username": getattr(settings, "TELEGRAM_BOT_USERNAME", ""),
    }
