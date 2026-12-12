"""Backward-compatible account access check. No Telegram membership is verified."""

from coremovieshub.models import MembershipVerification


def can_access_telegram_content(user) -> bool:
    """Allow active MoviesHub accounts unless staff explicitly paused them."""
    if not getattr(user, "is_authenticated", False):
        return False
    if not getattr(user, "is_active", True):
        return False
    legacy_record = MembershipVerification.objects.filter(user=user).only("admin_paused").first()
    return not bool(legacy_record and legacy_record.admin_paused)
