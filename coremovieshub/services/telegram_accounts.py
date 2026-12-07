"""Create and authenticate MoviesHub accounts from Telegram channel membership.

Telegram only exposes the profile fields included in the Bot API User object
and Telegram Login Widget payload. This service deliberately stores no phone
number, email address, contact list, or other data Telegram does not provide.
"""

from __future__ import annotations

import hashlib
import hmac
import time
from typing import Any

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.utils import timezone

from coremovieshub.models import MembershipVerification
from coremovieshub.services.user_activity import record_user_activity

MEMBER_STATUSES = {"member", "administrator", "creator"}


def _clean_text(value: Any, limit: int = 150) -> str:
    if value is None:
        return ""
    return str(value).strip()[:limit]


def is_member_status(status: str, is_member: bool | None = None) -> bool:
    """Interpret Telegram ChatMember statuses, including restricted members."""
    if status in MEMBER_STATUSES:
        return True
    return status == "restricted" and bool(is_member)


def _new_telegram_username(telegram_id: str) -> str:
    """Return a deterministic username without taking over a normal account."""
    User = get_user_model()
    base = f"telegram_{telegram_id}"[:150]
    candidate = base
    suffix = 1
    while User.objects.filter(username=candidate).exists():
        candidate = f"{base[:140]}_{suffix}"
        suffix += 1
    return candidate


def sync_channel_membership(
    *,
    chat_id: int | str,
    telegram_user: dict[str, Any],
    status: str,
    is_member: bool | None = None,
    record_join_event: bool = True,
) -> MembershipVerification | None:
    """Idempotently sync membership learned from join updates, login or /start."""
    try:
        return _sync_channel_membership_atomic(
            chat_id=chat_id,
            telegram_user=telegram_user,
            status=status,
            is_member=is_member,
            record_join_event=record_join_event,
        )
    except IntegrityError:
        telegram_id = str(telegram_user.get("id") or "").strip()
        configured_chat_id = getattr(settings, "MAIN_CHANNEL_ID", None)
        if (
            configured_chat_id is not None
            and str(chat_id) == str(configured_chat_id)
            and telegram_id.isdigit()
            and is_member_status(status, is_member)
        ):
            existing = (
                MembershipVerification.objects.select_related("user")
                .filter(telegram_id=telegram_id)
                .first()
            )
            if existing:
                return existing
        raise


@transaction.atomic
def _sync_channel_membership_atomic(
    *,
    chat_id: int | str,
    telegram_user: dict[str, Any],
    status: str,
    is_member: bool | None = None,
    record_join_event: bool = True,
) -> MembershipVerification | None:
    """Create/update the account when joining the configured channel.

    The same function also records leaves/bans so Telegram-created accounts
    lose platform access until the member rejoins.
    """
    configured_chat_id = getattr(settings, "MAIN_CHANNEL_ID", None)
    if configured_chat_id is None or str(chat_id) != str(configured_chat_id):
        return None

    raw_id = telegram_user.get("id")
    telegram_id = str(raw_id or "").strip()
    if not telegram_id.isdigit():
        return None

    joined = is_member_status(status, is_member)
    verification = (
        MembershipVerification.objects.select_for_update()
        .select_related("user")
        .filter(telegram_id=telegram_id)
        .first()
    )

    if not joined:
        if verification and verification.membership_status:
            verification.membership_status = False
            verification.save(update_fields=["membership_status"])
            record_user_activity(
                verification.user,
                "channel_left",
                "Left the official MoviesHub Telegram channel",
            )
        return verification

    User = get_user_model()
    first_name = _clean_text(telegram_user.get("first_name"))
    last_name = _clean_text(telegram_user.get("last_name"))
    telegram_username = _clean_text(telegram_user.get("username"), 255)
    language_code = _clean_text(telegram_user.get("language_code"), 20)

    created = False
    was_member = bool(verification and verification.membership_status)
    if verification:
        user = verification.user
    else:
        user = User(
            username=_new_telegram_username(telegram_id),
            first_name=first_name,
            last_name=last_name,
            email="",
        )
        user.set_unusable_password()
        user.save()
        verification = MembershipVerification(user=user)
        verification.telegram_id = telegram_id
        verification.account_created_from_telegram = True
        created = True

    # Refresh Telegram-generated profile names on rejoin. For accounts that
    # existed before Telegram was linked, only fill empty name fields.
    can_refresh_names = created or verification.account_created_from_telegram
    if first_name and (can_refresh_names or not user.first_name):
        user.first_name = first_name
    if last_name and (can_refresh_names or not user.last_name):
        user.last_name = last_name
    if user.pk and (first_name or last_name):
        user.save(update_fields=["first_name", "last_name"])

    verification.telegram_id = telegram_id
    if telegram_username:
        verification.telegram_username = telegram_username
    if language_code:
        verification.telegram_language_code = language_code
    verification.membership_status = True
    verification.verified_at = timezone.now()
    verification.save()
    if created:
        creation_summary = (
            "MoviesHub account created from a Telegram channel join"
            if record_join_event
            else "MoviesHub account created after Telegram membership was confirmed"
        )
        record_user_activity(user, "account_created", creation_summary)
    if not was_member and record_join_event:
        record_user_activity(
            user, "channel_joined", "Joined the official MoviesHub Telegram channel"
        )
    return verification


def validate_telegram_login_payload(
    payload: dict[str, Any], *, now: int | None = None, max_age_seconds: int = 86400
) -> bool:
    """Verify Telegram Login Widget HMAC and reject stale/future auth payloads."""
    if not isinstance(payload, dict):
        return False

    token = str(getattr(settings, "TELEGRAM_BOT_TOKEN", "") or "")
    received_hash = payload.get("hash")
    if not token or not isinstance(received_hash, str) or len(received_hash) != 64:
        return False

    auth_date_raw = payload.get("auth_date")
    try:
        auth_date = int(auth_date_raw)
        user_id = str(payload.get("id", ""))
    except (TypeError, ValueError):
        return False
    if not user_id.isdigit():
        return False

    current_time = int(time.time()) if now is None else int(now)
    if auth_date > current_time + 60 or current_time - auth_date > max_age_seconds:
        return False

    # Telegram's documented Login Widget signature: derive the secret key
    # from the bot token, then HMAC the sorted data-check string.
    data_items = []
    for key, value in payload.items():
        if key == "hash" or value is None:
            continue
        if isinstance(value, (dict, list)):
            return False
        if isinstance(value, bool):
            value = "true" if value else "false"
        data_items.append((str(key), str(value)))
    data_check_string = "\n".join(
        f"{key}={value}" for key, value in sorted(data_items, key=lambda item: item[0])
    )
    secret_key = hashlib.sha256(token.encode("utf-8")).digest()
    expected_hash = hmac.new(
        secret_key, data_check_string.encode("utf-8"), hashlib.sha256
    ).hexdigest()
    return hmac.compare_digest(received_hash.lower(), expected_hash)


def can_access_telegram_content(user) -> bool:
    """Apply live channel membership to automatically created Telegram users.

    Existing password-based MoviesHub accounts retain their previous access
    behaviour; only accounts created from a Telegram join event are gated here.
    """
    if not getattr(user, "is_authenticated", False):
        return False
    if not getattr(user, "is_active", True):
        return False
    verification = MembershipVerification.objects.filter(user=user).first()
    if not verification:
        return True
    if verification.admin_paused:
        return False
    if not verification.account_created_from_telegram:
        return True
    return bool(verification.membership_status)
