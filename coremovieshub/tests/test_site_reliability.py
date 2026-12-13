from django.test import TestCase
from django.contrib.auth import get_user_model
from django.utils import timezone
from django.urls import reverse

from coremovieshub.models import TelegramMovie


class SiteReliabilityTests(TestCase):
    def test_favicon_does_not_404(self):
        response = self.client.get("/favicon.ico")
        self.assertIn(response.status_code, (204, 301, 302))

    def test_healthz_ok(self):
        self.assertEqual(self.client.get(reverse("healthz")).status_code, 200)

    def test_bootstrap_bundle_loaded_once(self):
        html = self.client.get(reverse("home")).content.decode()
        self.assertEqual(html.count("bootstrap.bundle.min.js"), 1)

    def test_telegram_handoff_does_not_depend_on_file_size_or_download_gateway(self):
        movie = TelegramMovie(
            telegram_message_link="https://t.me/c/1234567890/42",
            file_size_bytes=9 * 1024 * 1024 * 1024,
            download_authorized=True,
            download_rights_basis="permission",
            download_rights_status="approved",
            download_rights_reference="https://rights.example.test/permission",
            download_rights_scope="Telegram channel distribution; worldwide",
            download_rights_reviewed_by=get_user_model()(username="rights-reviewer"),
            download_rights_reviewed_at=timezone.now(),
        )
        self.assertTrue(movie.can_open_on_telegram)
        self.assertTrue(movie.has_download)

    def test_explicit_website_only_scope_blocks_telegram_handoff(self):
        movie = TelegramMovie(
            telegram_message_link="https://t.me/c/1234567890/42",
            download_authorized=True,
            download_rights_basis="permission",
            download_rights_status="approved",
            download_rights_reference="https://rights.example.test/permission",
            download_rights_scope="Worldwide website distribution only",
            download_rights_reviewed_by=get_user_model()(username="rights-reviewer"),
            download_rights_reviewed_at=timezone.now(),
        )
        self.assertTrue(movie.download_rights_verified)
        self.assertFalse(movie.can_open_on_telegram)
        self.assertFalse(movie.has_download)

    def test_telegram_handoff_accepts_approved_worldwide_scope_without_telegram_word(self):
        movie = TelegramMovie(
            telegram_message_link="https://t.me/c/1234567890/42",
            download_authorized=True,
            download_rights_basis="permission",
            download_rights_status="approved",
            download_rights_reference="https://rights.example.test/permission",
            download_rights_scope="worldwide",
            download_rights_reviewed_by=get_user_model()(username="rights-reviewer-worldwide"),
            download_rights_reviewed_at=timezone.now(),
        )
        self.assertTrue(movie.download_rights_verified)
        self.assertTrue(movie.telegram_distribution_verified)
        self.assertTrue(movie.can_open_on_telegram)

    def test_telegram_handoff_does_not_require_a_bot_file_id(self):
        movie = TelegramMovie(
            telegram_message_link="https://t.me/c/1234567890/42",
            telegram_file_id="",
            download_authorized=True,
            download_rights_basis="permission",
            download_rights_status="approved",
            download_rights_reference="https://rights.example.test/permission",
            download_rights_scope="Telegram channel distribution; worldwide",
            download_rights_reviewed_by=get_user_model()(username="rights-reviewer"),
            download_rights_reviewed_at=timezone.now(),
        )
        self.assertTrue(movie.can_open_on_telegram)
