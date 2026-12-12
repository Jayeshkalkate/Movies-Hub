"""Automatic featured-title selection for the MoviesHub homepage."""

from django.db import transaction
from django.db.models import F

from coremovieshub.models import TelegramMovie


def get_homepage_featured_movies(limit=8):
    """Select homepage features automatically, without requiring admin curation.

    The ranking favours real catalogue engagement, then rating and recency. Upcoming
    records are excluded so the spotlight reflects titles already in the library.
    """
    limit = max(1, min(int(limit or 8), 20))
    return list(
        TelegramMovie.objects.select_related("category", "channel")
        .exclude(status="upcoming")
        .order_by("-views", F("rating").desc(nulls_last=True), "-created_at", "-pk")[:limit]
    )


def update_featured_movies(limit=8):
    """Persist the current automatic selection to the is_featured display flag."""
    current = get_homepage_featured_movies(limit=limit)
    current_ids = [movie.pk for movie in current]
    with transaction.atomic():
        TelegramMovie.objects.filter(is_featured=True).exclude(pk__in=current_ids).update(
            is_featured=False
        )
        if current_ids:
            TelegramMovie.objects.filter(pk__in=current_ids).exclude(is_featured=True).update(
                is_featured=True
            )
    return current
