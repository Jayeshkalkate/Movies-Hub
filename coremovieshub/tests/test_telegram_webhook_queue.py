import json

from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from datetime import timedelta

from coremovieshub.models import TelegramWebhookUpdate
from coremovieshub.management.commands.process_telegram_updates import _claim_next_update


@override_settings(TELEGRAM_SECRET="test-telegram-secret")
class TelegramWebhookQueueTests(TestCase):
    def post_update(self, payload, secret="test-telegram-secret"):
        return self.client.post(
            reverse("telegram_webhook"),
            data=json.dumps(payload),
            content_type="application/json",
            HTTP_X_TELEGRAM_BOT_API_SECRET_TOKEN=secret,
        )

    def test_webhook_persists_and_acknowledges_without_running_handlers(self):
        response = self.post_update({"update_id": 9001, "message": {"message_id": 1}})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "queued")
        job = TelegramWebhookUpdate.objects.get(update_id=9001)
        self.assertEqual(job.status, TelegramWebhookUpdate.Status.PENDING)
        self.assertEqual(job.payload["update_id"], 9001)

    def test_duplicate_update_is_idempotent(self):
        payload = {"update_id": 9002, "message": {"message_id": 2}}
        first = self.post_update(payload)
        second = self.post_update(payload)
        self.assertEqual(first.status_code, 200)
        self.assertEqual(second.status_code, 200)
        self.assertEqual(second.json()["status"], "duplicate")
        self.assertEqual(TelegramWebhookUpdate.objects.filter(update_id=9002).count(), 1)

    def test_bad_secret_is_rejected(self):
        response = self.post_update({"update_id": 9003}, secret="wrong")
        self.assertEqual(response.status_code, 403)
        self.assertFalse(TelegramWebhookUpdate.objects.filter(update_id=9003).exists())

    def test_invalid_json_is_rejected(self):
        response = self.client.post(
            reverse("telegram_webhook"),
            data="not-json",
            content_type="application/json",
            HTTP_X_TELEGRAM_BOT_API_SECRET_TOKEN="test-telegram-secret",
        )
        self.assertEqual(response.status_code, 400)

    def test_missing_update_id_is_rejected(self):
        response = self.post_update({"message": {"message_id": 4}})
        self.assertEqual(response.status_code, 400)
    def test_oversized_content_length_is_rejected_before_body_processing(self):
        response = self.client.generic(
            "POST",
            reverse("telegram_webhook"),
            data=b"{}",
            content_type="application/json",
            HTTP_X_TELEGRAM_BOT_API_SECRET_TOKEN="test-telegram-secret",
            CONTENT_LENGTH=str(2 * 1024 * 1024),
        )
        self.assertEqual(response.status_code, 413)
    def test_delayed_earlier_update_blocks_later_conversation_message(self):
        now = timezone.now()
        TelegramWebhookUpdate.objects.create(
            update_id=9010,
            payload={"update_id": 9010, "message": {}},
            status=TelegramWebhookUpdate.Status.PENDING,
            available_at=now + timedelta(minutes=1),
        )
        TelegramWebhookUpdate.objects.create(
            update_id=9011,
            payload={"update_id": 9011, "message": {}},
            status=TelegramWebhookUpdate.Status.PENDING,
            available_at=now - timedelta(seconds=1),
        )

        # ConversationHandler updates must remain in Telegram's original order.
        self.assertIsNone(_claim_next_update())

    def test_oldest_update_is_claimed_before_later_updates(self):
        now = timezone.now()
        first = TelegramWebhookUpdate.objects.create(
            update_id=9020,
            payload={"update_id": 9020, "message": {}},
            available_at=now - timedelta(seconds=1),
        )
        TelegramWebhookUpdate.objects.create(
            update_id=9021,
            payload={"update_id": 9021, "message": {}},
            available_at=now - timedelta(seconds=1),
        )

        claimed = _claim_next_update()
        self.assertEqual(claimed["id"], first.pk)
        first.refresh_from_db()
        self.assertEqual(first.status, TelegramWebhookUpdate.Status.PROCESSING)

