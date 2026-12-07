"""Automatic featured-title selection for the MoviesHub homepage."""

from django.db.models import F

from coremovieshub.models import TelegramMovie


def get_homepage_featured_movies(limit=8):
    """Prefer owner-curated picks, then automatically fill from the live catalogue.

    If no titles have been manually marked as featured, the homepage still has a
    featured row. The fallback favours engagement, then rating and recency, and
    excludes upcoming records so the spotlight reflects content actually present.
    """
    limit = max(1, min(int(limit or 8), 20))
    base = TelegramMovie.objects.select_related("category", "channel")
    curated = list(
        base.filter(is_featured=True).order_by("-views", F("rating").desc(nulls_last=True), "-created_at")[:limit]
    )
    selected_ids = [movie.pk for movie in curated]
    remaining = limit - len(curated)
    if remaining > 0:
        automatic = list(
            base.exclude(pk__in=selected_ids)
            .exclude(status="upcoming")
            .order_by("-views", F("rating").desc(nulls_last=True), "-created_at")[:remaining]
        )
        curated.extend(automatic)
    return curated


def update_featured_movies(limit=8):
    """Retain the old management command API; auto-pick available best performers."""
    current = get_homepage_featured_movies(limit=limit)
    current_ids = [movie.pk for movie in current]
    TelegramMovie.objects.update(is_featured=False)
    if current_ids:
        TelegramMovie.objects.filter(pk__in=current_ids).update(is_featured=True)
    return current
