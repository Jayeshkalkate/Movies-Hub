"""Legal streaming availability lookup through TMDB watch-provider data."""

from __future__ import annotations

import logging
from urllib.parse import quote

import requests
from django.conf import settings
from django.core.cache import cache

logger = logging.getLogger(__name__)
CACHE_TTL = 60 * 60 * 6


def get_watch_options(movie, *, allow_network=True):
    """Return region-specific provider groups and a JustWatch search fallback.

    TMDB watch-provider data is optional. When no API key or provider data is
    available, the UI still offers a title search on JustWatch instead of
    pretending that a specific service carries the title.
    """
    region = getattr(settings, "WATCH_PROVIDER_REGION", "IN") or "IN"
    query = quote(getattr(movie, "title", "") or "")
    justwatch_url = f"https://www.justwatch.com/{region.lower()}/search?q={query}"
    result = {
        "region": region,
        "offers": [],
        "justwatch_url": justwatch_url,
        "has_provider_data": False,
    }

    tmdb_id = getattr(movie, "tmdb_id", None)
    api_key = getattr(settings, "TMDB_API_KEY", "")
    if not tmdb_id or not api_key:
        return result

    media_type = "tv" if getattr(movie, "content_type", "") in {"series", "tvshow"} else "movie"
    cache_key = f"watch-providers:{media_type}:{tmdb_id}:{region}"
    cached = cache.get(cache_key)
    if cached is not None:
        result.update(cached)
        return result

    # Detail pages can request cached-only data to avoid waiting for a third-
    # party provider API. The JustWatch search fallback remains available.
    if not allow_network:
        return result

    try:
        response = requests.get(
            f"{settings.TMDB_BASE_URL}/{media_type}/{int(tmdb_id)}/watch/providers",
            params={"api_key": api_key},
            timeout=5,
        )
        response.raise_for_status()
        payload = response.json() or {}
        region_data = (payload.get("results") or {}).get(region, {}) or {}
        offers = []
        for key, label in (
            ("flatrate", "Stream"),
            ("free", "Free"),
            ("ads", "With ads"),
            ("rent", "Rent"),
            ("buy", "Buy"),
        ):
            providers = region_data.get(key) or []
            names = []
            seen = set()
            for provider in providers:
                name = (provider.get("provider_name") or "").strip()
                if name and name not in seen:
                    seen.add(name)
                    names.append(name)
            if names:
                offers.append({"label": label, "providers": names})

        result.update({
            "offers": offers,
            "has_provider_data": bool(offers),
            "justwatch_url": region_data.get("link") or justwatch_url,
        })
        cache.set(cache_key, {
            "offers": result["offers"],
            "has_provider_data": result["has_provider_data"],
            "justwatch_url": result["justwatch_url"],
        }, CACHE_TTL)
    except (requests.RequestException, ValueError, TypeError) as exc:
        logger.info("Watch-provider lookup unavailable for %s: %s", tmdb_id, exc)
    except Exception:
        logger.exception("Unexpected watch-provider lookup failure for %s", tmdb_id)

    return result
