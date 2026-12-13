"""Automatic featured-title selection for the MoviesHub homepage.

Featured flags are maintained from catalogue performance; staff do not need to
manually curate individual titles. The homepage also computes the list live so
it remains populated if a background refresh has not run yet.
"""

from django.db.models import F

from coremovieshub.models import TelegramMovie


def _ranked_movies(limit=8):
    limit = max(1, min(int(limit or 8), 20))
    return list(
        TelegramMovie.objects.select_related("category", "channel")
        .exclude(status="upcoming")
        .order_by("-views", F("rating").desc(nulls_last=True), "-created_at", "-pk")[:limit]
    )


def get_homepage_featured_movies(limit=8):
    """Return the current top catalogue titles, automatically ranked."""
    return _ranked_movies(limit)


def update_featured_movies(limit=8):
    """Persist the current automatic top picks into ``is_featured`` flags."""
    current = _ranked_movies(limit)
    current_ids = [movie.pk for movie in current]
    TelegramMovie.objects.exclude(pk__in=current_ids).filter(is_featured=True).update(is_featured=False)
    if current_ids:
        TelegramMovie.objects.filter(pk__in=current_ids).update(is_featured=True)
    return current


# Refresh the persisted flags after catalogue writes. QuerySet.update() is used
# inside update_featured_movies(), so this receiver cannot recurse.
from django.db import transaction
from django.db.models.signals import post_save, post_delete
from django.dispatch import receiver


def _schedule_featured_refresh(**kwargs):
    transaction.on_commit(update_featured_movies)


post_save.connect(_schedule_featured_refresh, sender=TelegramMovie, dispatch_uid="movieshub_auto_featured_save")
post_delete.connect(_schedule_featured_refresh, sender=TelegramMovie, dispatch_uid="movieshub_auto_featured_delete")
