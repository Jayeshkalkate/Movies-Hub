"""Authentication activity signals."""

from django.contrib.auth.signals import user_logged_in, user_logged_out
from django.dispatch import receiver

from .services.user_activity import record_user_activity


@receiver(user_logged_in)
def log_user_login(sender, request, user, **kwargs):
    if request and request.path.startswith("/telegram/login/"):
        record_user_activity(
            user, "telegram_login", "Signed in to MoviesHub with Telegram"
        )
    else:
        record_user_activity(user, "login", "Signed in to MoviesHub")


@receiver(user_logged_out)
def log_user_logout(sender, request, user, **kwargs):
    if user is not None:
        record_user_activity(user, "logout", "Signed out of MoviesHub")
