"""Delivery and requester notification helpers for MoviesHub content requests."""

from __future__ import annotations

import logging

import requests
from django.conf import settings
from django.core.mail import send_mail
from django.urls import reverse
from django.utils import timezone

from coremovieshub.models import MembershipVerification, ContentRequest
from .telegram_api import method_url

logger = logging.getLogger(__name__)


def _request_status_message(content_request: ContentRequest) -> str:
    status = content_request.get_status_display()
    title = content_request.title
    if content_request.status == ContentRequest.Status.NEW:
        return (
            f"Hi {content_request.requester.username}, we have received your MoviesHub request "
            f'"{title}". Our target is to review it within 12 hours. '
            "You can follow its progress from My Requests on MoviesHub."
        )
    if content_request.status == ContentRequest.Status.PUBLISHED and content_request.published_movie_id:
        base_url = (getattr(settings, "BASE_URL", "https://movies-hub-6dhp.onrender.com") or "").rstrip("/")
        movie_path = reverse("movie_detail", args=[content_request.published_movie_id])
        return (
            f"Good news, {content_request.requester.username}! Your requested content "
            f'"{title}" is now available on MoviesHub.\n\n'
            f"Open it here: {base_url}{movie_path}\n\nThank you for helping us improve MoviesHub."
        )
    if content_request.status == ContentRequest.Status.UNAVAILABLE:
        return (
            f"Hi {content_request.requester.username}, we checked your MoviesHub request "
            f'"{title}" but could not find a reliable available source right now. '
            "You can submit another request whenever you like."
        )
    return (
        f"Hi {content_request.requester.username}, your MoviesHub request "
        f'"{title}" has been updated. Current status: {status}. '
        "You can view the latest details in My Requests on MoviesHub."
    )


def notify_content_requester(content_request: ContentRequest) -> dict:
    """Send a best-effort Telegram DM and/or email; in-app status is always retained."""
    user = content_request.requester
    message = _request_status_message(content_request)
    sent_via: list[str] = []
    errors: list[str] = []

    token = (getattr(settings, "TELEGRAM_BOT_TOKEN", "") or "").strip()
    if token:
        try:
            verification = MembershipVerification.objects.filter(user=user).first()
            telegram_id = (getattr(verification, "telegram_id", "") or "").strip()
            if telegram_id:
                response = requests.post(
                    method_url("sendMessage", token=token),
                    json={"chat_id": telegram_id, "text": message, "disable_web_page_preview": False},
                    timeout=8,
                )
                payload = response.json() if response.content else {}
                if response.ok and payload.get("ok"):
                    sent_via.append("telegram")
                else:
                    errors.append("Telegram message could not be delivered. The user may need to start the bot first.")
        except Exception as exc:  # noqa: BLE001 - notification failure must not break staff actions
            logger.warning("Telegram request notification failed for request %s: %s", content_request.pk, exc)
            errors.append("Telegram notification failed.")

    mail_configured = bool(
        getattr(settings, "EMAIL_HOST_USER", "")
        and getattr(settings, "EMAIL_HOST_PASSWORD", "")
    )
    if user.email and mail_configured:
        try:
            send_mail(
                subject=f"MoviesHub request update: {content_request.title}",
                message=message,
                from_email=getattr(settings, "DEFAULT_FROM_EMAIL", "noreply@movieshub.com"),
                recipient_list=[user.email],
                fail_silently=False,
            )
            sent_via.append("email")
        except Exception as exc:  # noqa: BLE001
            logger.warning("Email request notification failed for request %s: %s", content_request.pk, exc)
            errors.append("Email notification failed.")
    elif user.email and not mail_configured:
        errors.append("Email delivery is not configured on this deployment.")

    content_request.notification_channels = sent_via or ["in_app"]
    content_request.notification_error = " ".join(errors)[:1000]
    if sent_via:
        content_request.requester_notified_at = timezone.now()
    content_request.save(update_fields=[
        "notification_channels", "notification_error", "requester_notified_at", "updated_at",
    ])
    return {"channels": content_request.notification_channels, "errors": errors}
