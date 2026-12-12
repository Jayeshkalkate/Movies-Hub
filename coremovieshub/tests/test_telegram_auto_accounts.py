import hashlib
import hmac
import json
import time
from unittest.mock import AsyncMock, patch

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse

from coremovieshub.models import MembershipVerification
from coremovieshub.services.telegram_accounts import (
    can_access_telegram_content,
    sync_channel_membership,
    validate_telegram_login_payload,
)


BOT_TOKEN = "123456:test-bot-token"
MAIN_CHANNEL = -1001234567890


def signed_login_payload(**extra):
    payload = {
        "id": "987654321",
        "first_name": "Aarav",
        "last_name": "Shah",
        "username": "aarav_movies",
        "language_code": "en",
        "auth_date": int(time.time()),
    }
    payload.update(extra)
    check_string = "\n".join(
        f"{key}={value}" for key, value in sorted(payload.items())
    )
    secret_key = hashlib.sha256(BOT_TOKEN.encode()).digest()
    payload["hash"] = hmac.new(
        secret_key, check_string.encode(), hashlib.sha256
    ).hexdigest()
    return payload


@override_settings(MAIN_CHANNEL_ID=MAIN_CHANNEL, TELEGRAM_BOT_TOKEN=BOT_TOKEN)
class TelegramAutoAccountTests(TestCase):
    def setUp(self):
        self.profile = {
            "id": 987654321,
            "first_name": "Aarav",
            "last_name": "Shah",
            "username": "aarav_movies",
            "language_code": "en",
        }

    def test_channel_join_creates_minimal_account_and_verification(self):
        verification = sync_channel_membership(
            chat_id=MAIN_CHANNEL,
            telegram_user=self.profile,
            status="member",
        )

        self.assertIsNotNone(verification)
        user = verification.user
        self.assertEqual(user.username, "telegram_987654321")
        self.assertEqual(user.first_name, "Aarav")
        self.assertEqual(user.last_name, "Shah")
        self.assertEqual(user.email, "")
        self.assertFalse(user.has_usable_password())
        self.assertEqual(verification.telegram_id, "987654321")
        self.assertEqual(verification.telegram_username, "aarav_movies")
        self.assertEqual(verification.telegram_language_code, "en")
        self.assertTrue(verification.account_created_from_telegram)
        self.assertTrue(verification.membership_status)
        self.assertTrue(can_access_telegram_content(user))

    def test_repeated_join_updates_same_account_and_leaving_does_not_block_site_access(self):
        first = sync_channel_membership(
            chat_id=MAIN_CHANNEL,
            telegram_user=self.profile,
            status="member",
        )
        repeated = sync_channel_membership(
            chat_id=MAIN_CHANNEL,
            telegram_user={**self.profile, "first_name": "Aarav Updated"},
            status="member",
        )

        self.assertEqual(first.pk, repeated.pk)
        self.assertEqual(get_user_model().objects.count(), 1)
        self.assertEqual(repeated.user.first_name, "Aarav Updated")

        left = sync_channel_membership(
            chat_id=MAIN_CHANNEL,
            telegram_user=self.profile,
            status="left",
        )
        self.assertFalse(left.membership_status)
        self.assertTrue(can_access_telegram_content(left.user))


    def test_staff_pause_still_blocks_movieshub_access(self):
        verification = sync_channel_membership(
            chat_id=MAIN_CHANNEL,
            telegram_user=self.profile,
            status="member",
        )
        verification.admin_paused = True
        verification.save(update_fields=["admin_paused"])
        self.assertFalse(can_access_telegram_content(verification.user))

    def test_unlinked_password_account_does_not_need_telegram_membership(self):
        user = get_user_model().objects.create_user(
            username="website-user", password="strong-password-123"
        )
        self.assertTrue(can_access_telegram_content(user))

    def test_only_configured_main_channel_creates_accounts(self):
        result = sync_channel_membership(
            chat_id=-1009999999999,
            telegram_user=self.profile,
            status="member",
        )
        self.assertIsNone(result)
        self.assertEqual(get_user_model().objects.count(), 0)

    def test_existing_linked_password_account_is_reused(self):
        user = get_user_model().objects.create_user(
            username="existing-member", password="strong-password-123"
        )
        verification = MembershipVerification.objects.create(
            user=user,
            telegram_id="987654321",
            account_created_from_telegram=False,
        )

        updated = sync_channel_membership(
            chat_id=MAIN_CHANNEL,
            telegram_user=self.profile,
            status="member",
        )

        self.assertEqual(updated.pk, verification.pk)
        self.assertEqual(updated.user_id, user.pk)
        self.assertEqual(get_user_model().objects.count(), 1)
        self.assertFalse(updated.account_created_from_telegram)
        self.assertTrue(updated.membership_status)


    def test_backfill_does_not_log_a_new_join_event(self):
        from coremovieshub.models import UserActivityEvent

        verification = sync_channel_membership(
            chat_id=MAIN_CHANNEL,
            telegram_user=self.profile,
            status="member",
            record_join_event=False,
        )
        self.assertIsNotNone(verification)
        self.assertTrue(UserActivityEvent.objects.filter(
            user=verification.user,
            event_type=UserActivityEvent.EventType.ACCOUNT_CREATED,
        ).exists())
        self.assertFalse(UserActivityEvent.objects.filter(
            user=verification.user,
            event_type=UserActivityEvent.EventType.CHANNEL_JOINED,
        ).exists())

    def test_login_widget_signature_and_expiry_are_checked(self):
        payload = signed_login_payload()
        self.assertTrue(validate_telegram_login_payload(payload))

        tampered = {**payload, "first_name": "Someone Else"}
        self.assertFalse(validate_telegram_login_payload(tampered))

        stale = signed_login_payload(auth_date=int(time.time()) - 90000)
        self.assertFalse(validate_telegram_login_payload(stale))

    @patch(
        "coremovieshub.telegram_utils.check_telegram_membership",
        new_callable=AsyncMock,
        return_value=True,
    )
    def test_telegram_widget_login_creates_or_reuses_account(self, _membership_check):
        payload = signed_login_payload()
        response = self.client.post(
            reverse("telegram_login"),
            data=json.dumps(payload),
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["ok"])
        self.assertEqual(response.json()["redirect"], reverse("video_list"))
        user = get_user_model().objects.get(username="telegram_987654321")
        self.assertTrue(MembershipVerification.objects.get(user=user).membership_status)
        self.assertEqual(
            str(self.client.session.get("_auth_user_id")), str(user.pk)
        )

    @patch(
        "coremovieshub.telegram_utils.check_telegram_membership",
        new_callable=AsyncMock,
        return_value=False,
    )
    def test_telegram_widget_login_rejects_non_members(self, _membership_check):
        response = self.client.post(
            reverse("telegram_login"),
            data=json.dumps(signed_login_payload()),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 403)
        self.assertEqual(get_user_model().objects.count(), 0)
