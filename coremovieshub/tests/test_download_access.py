from unittest.mock import Mock, patch
from uuid import UUID

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse

from coremovieshub.models import (
    Category,
    MembershipVerification,
    TelegramChannel,
    TelegramMovie,
)


JOB_ID = "de305d54-75b4-431b-adb2-eb6b9e546014"


class MovieDownloadAccessTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username="movieshub-user",
            password="strong-password-123",
        )
        self.category = Category.objects.create(name="Action")
        self.channel = TelegramChannel.objects.create(
            name="MoviesHub Source",
            chat_id="-1001234567890",
            category=self.category,
        )
        self.movie = TelegramMovie.objects.create(
            title="Example Movie",
            channel=self.channel,
            telegram_file_id="authorized-source-file-id",
        )

    def test_movie_page_does_not_require_telegram_membership(self):
        MembershipVerification.objects.create(
            user=self.user,
            account_created_from_telegram=True,
            membership_status=False,
        )
        self.client.force_login(self.user)

        response = self.client.get(reverse("movie_detail", args=[self.movie.pk]))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Download in background")
        self.assertNotContains(response, "Verify Telegram to unlock")
        self.assertNotContains(response, "Verify Telegram access")

    def test_guest_is_prompted_to_sign_in(self):
        response = self.client.get(reverse("movie_detail", args=[self.movie.pk]))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Sign in to download")

    @override_settings(
        TELEGRAM_LOCAL_API_ENABLED=True,
        TELEGRAM_DOWNLOAD_GATEWAY_ENABLED=True,
        TELEGRAM_DOWNLOAD_GATEWAY_URL="http://telegram-gateway.internal",
        TELEGRAM_DOWNLOAD_GATEWAY_TOKEN="test-gateway-token",
    )
    @patch("coremovieshub.views.movies.requests.post")
    def test_signed_in_user_can_queue_download_without_channel_membership(self, mock_post):
        MembershipVerification.objects.create(
            user=self.user,
            account_created_from_telegram=True,
            membership_status=False,
        )
        queued = Mock()
        queued.status_code = 202
        queued.content = b'{"job_id":"' + JOB_ID.encode("ascii") + b'"}'
        queued.json.return_value = {"job_id": JOB_ID}
        mock_post.return_value = queued
        self.client.force_login(self.user)

        response = self.client.get(reverse("download_movie", args=[self.movie.pk]))

        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("download_job_progress", args=[self.movie.pk, UUID(JOB_ID)]), response.url)
        mock_post.assert_called_once()

        progress_response = self.client.get(response.url)
        self.assertEqual(progress_response.status_code, 200)
        self.assertContains(progress_response, "retrieving this file")
