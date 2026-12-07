"""Small, privacy-conscious activity and audit logging helpers."""

from __future__ import annotations

from typing import Any

from coremovieshub.models import UserActivityEvent


def record_user_activity(
    user=None,
    event_type: str = "",
    summary: str = "",
    *,
    actor=None,
    metadata: dict[str, Any] | None = None,
) -> UserActivityEvent | None:
    """Persist an event without collecting IP addresses or browser fingerprints."""
    if not event_type or not summary:
        return None

    if user is not None and not getattr(user, "pk", None):
        user = None
    if actor is not None and not getattr(actor, "pk", None):
        actor = None

    verification = None
    if user is not None:
        try:
            verification = user.membershipverification
        except Exception:  # noqa: BLE001 - log entry should not break user flows
            verification = None

    return UserActivityEvent.objects.create(
        user=user,
        actor=actor,
        event_type=event_type,
        summary=str(summary)[:255],
        target_username=(getattr(user, "username", "") or "")[:150],
        target_telegram_id=(getattr(verification, "telegram_id", "") or "")[:50],
        metadata=metadata or {},
    )
