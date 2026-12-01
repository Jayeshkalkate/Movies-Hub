from django.test import SimpleTestCase

from coremovieshub.utils.log_sanitizer import sanitize_external_error


class ExternalErrorSanitizerTests(SimpleTestCase):
    def test_masks_tmdb_query_key_and_telegram_bot_token(self):
        message = (
            "GET https://api.example.test/search?api_key=tmdb-secret&query=Title "
            "https://api.telegram.org/bot123456:bot-secret/sendMessage"
        )
        cleaned = sanitize_external_error(message)
        self.assertNotIn("tmdb-secret", cleaned)
        self.assertNotIn("bot-secret", cleaned)
        self.assertIn("[REDACTED]", cleaned)

    def test_masks_bearer_and_basic_url_credentials(self):
        message = "Authorization: Bearer abc.def https://user:password@example.test/path"
        cleaned = sanitize_external_error(message)
        self.assertNotIn("abc.def", cleaned)
        self.assertNotIn("user:password", cleaned)

    def test_limits_diagnostic_length(self):
        self.assertEqual(len(sanitize_external_error("x" * 5000, limit=120)), 120)
