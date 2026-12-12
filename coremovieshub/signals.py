"""Authentication activity and automatic catalogue-feature signals."""

import logging

from django.db import transaction
from django.contrib.auth.signals import user_logged_in, user_logged_out
from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver

from .models import TelegramMovie
from .services.featured import update_featured_movies
from .services.user_activity import record_user_activity

logger = logging.getLogger(__name__)


@receiver(user_logged_in)
def log_user_login(sender, request, user, **kwargs):
    record_user_activity(user, "login", "Signed in to MoviesHub")


@receiver(user_logged_out)
def log_user_logout(sender, request, user, **kwargs):
    if user is not None:
        record_user_activity(user, "logout", "Signed out of MoviesHub")


def _schedule_featured_refresh():
    # Defer until the movie write commits. QuerySet.update() inside the service
    # does not re-trigger these signals, so this cannot recurse.
    def refresh_safely():
        try:
            update_featured_movies()
        except Exception:  # noqa: BLE001 - catalogue saves must not fail on a feature refresh
            logger.exception("Automatic featured-title refresh failed")

    transaction.on_commit(refresh_safely)


@receiver(post_save, sender=TelegramMovie)
def refresh_featured_after_movie_save(sender, instance, **kwargs):
    _schedule_featured_refresh()


@receiver(post_delete, sender=TelegramMovie)
def refresh_featured_after_movie_delete(sender, instance, **kwargs):
    _schedule_featured_refresh()
