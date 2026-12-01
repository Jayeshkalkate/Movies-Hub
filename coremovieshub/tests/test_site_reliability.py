from django.test import TestCase, override_settings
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

    def test_website_download_limit_is_bot_api_limit(self):
        movie = TelegramMovie(file_size_bytes=25 * 1024 * 1024)
        self.assertFalse(movie.can_download_from_website)
        movie.file_size_bytes = 5 * 1024 * 1024
        self.assertTrue(movie.can_download_from_website)
