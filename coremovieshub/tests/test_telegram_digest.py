from types import SimpleNamespace
from unittest.mock import AsyncMock

from asgiref.sync import async_to_sync
from django.test import TestCase

from coremovieshub.bot.handlers import digest_subscribe, digest_unsubscribe
from coremovieshub.models import TelegramDigestSubscription
from coremovieshub.services.telegram_digest import build_weekly_digest


class TelegramDigestFlowTests(TestCase):
    def make_update(self, chat_type="private"):
        message = SimpleNamespace(reply_text=AsyncMock())
        return SimpleNamespace(
            effective_chat=SimpleNamespace(id=987654321, type=chat_type),
            effective_user=SimpleNamespace(username="movie_fan"),
            effective_message=message,
        )

    def test_private_user_can_subscribe_then_unsubscribe(self):
        update = self.make_update()
        context = SimpleNamespace(args=[])

        async_to_sync(digest_subscribe)(update, context)
        subscription = TelegramDigestSubscription.objects.get(chat_id=987654321)
        self.assertTrue(subscription.is_active)
        self.assertEqual(subscription.username, "movie_fan")

        async_to_sync(digest_unsubscribe)(update, context)
        subscription.refresh_from_db()
        self.assertFalse(subscription.is_active)
        self.assertEqual(update.effective_message.reply_text.await_count, 2)

    def test_group_chat_cannot_subscribe(self):
        update = self.make_update(chat_type="group")
        async_to_sync(digest_subscribe)(update, SimpleNamespace(args=[]))
        self.assertFalse(
            TelegramDigestSubscription.objects.filter(chat_id=987654321).exists()
        )

    def test_weekly_digest_contains_platform_and_legal_availability_links(self):
        movie = SimpleNamespace(pk=42, title="Sample Film", year=2025)
        message = build_weekly_digest([movie], "https://movies-hub.example", "IN")
        self.assertIn("https://movies-hub.example/movie/42/", message)
        self.assertIn("https://www.justwatch.com/in/search?q=Sample%20Film", message)
        self.assertIn("/digest_unsubscribe", message)
