from django.test import SimpleTestCase, override_settings

from coremovieshub.services.telegram_api import api_root, bot_client_kwargs, method_url


class TelegramApiConfigurationTests(SimpleTestCase):
    @override_settings(TELEGRAM_API_BASE_URL="http://telegram-api.internal:8081")
    def test_method_url_uses_configured_api_root(self):
        self.assertEqual(
            method_url("getMe", token="123:secret"),
            "http://telegram-api.internal:8081/bot123:secret/getMe",
        )

    @override_settings(
        TELEGRAM_API_BASE_URL="http://telegram-api.internal:8081",
        TELEGRAM_LOCAL_API_ENABLED=True,
    )
    def test_python_telegram_bot_uses_local_mode_urls(self):
        self.assertEqual(
            bot_client_kwargs(),
            {
                "base_url": "http://telegram-api.internal:8081/bot",
                "base_file_url": "http://telegram-api.internal:8081/file/bot",
                "local_mode": True,
            },
        )
