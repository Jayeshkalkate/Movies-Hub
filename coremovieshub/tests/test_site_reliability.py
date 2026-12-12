from django.test import TestCase, override_settings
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

    def test_hosted_bot_api_download_limit_is_20mb(self):
        movie = TelegramMovie(
            telegram_file_id="test-file-id",
            file_size_bytes=25 * 1024 * 1024,
            download_authorized=True,
            download_rights_basis="permission",
            download_rights_status="approved",
            download_rights_reference="https://rights.example.test/permission",
            download_rights_scope="Worldwide direct website downloads",
            download_rights_reviewed_by=get_user_model()(username="rights-reviewer"),
            download_rights_reviewed_at=timezone.now(),
        )
        self.assertFalse(movie.can_download_from_website)
        movie.file_size_bytes = 5 * 1024 * 1024
        self.assertTrue(movie.can_download_from_website)

    @override_settings(
        TELEGRAM_LOCAL_API_ENABLED=True,
        TELEGRAM_DOWNLOAD_GATEWAY_ENABLED=True,
    )
    def test_local_bot_api_allows_large_website_downloads(self):
        movie = TelegramMovie(
            telegram_file_id="test-file-id",
            file_size_bytes=9 * 1024 * 1024 * 1024,
            download_authorized=True,
            download_rights_basis="permission",
            download_rights_status="approved",
            download_rights_reference="https://rights.example.test/permission",
            download_rights_scope="Worldwide direct website downloads",
            download_rights_reviewed_by=get_user_model()(username="rights-reviewer"),
            download_rights_reviewed_at=timezone.now(),
        )
        self.assertTrue(movie.can_download_from_website)
        self.assertTrue(movie.has_download)

    @override_settings(
        TELEGRAM_LOCAL_API_ENABLED=True,
        TELEGRAM_DOWNLOAD_GATEWAY_ENABLED=False,
    )
    def test_local_bot_api_requires_private_download_gateway(self):
        movie = TelegramMovie(
            telegram_file_id="test-file-id",
            file_size_bytes=9 * 1024 * 1024 * 1024,
            download_authorized=True,
            download_rights_basis="permission",
            download_rights_status="approved",
            download_rights_reference="https://rights.example.test/permission",
            download_rights_scope="Worldwide direct website downloads",
            download_rights_reviewed_by=get_user_model()(username="rights-reviewer"),
            download_rights_reviewed_at=timezone.now(),
        )
        self.assertFalse(movie.can_download_from_website)
