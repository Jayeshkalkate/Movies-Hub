from unittest.mock import Mock, patch
from uuid import UUID

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from coremovieshub.services.personalized_recommendations import get_personalized_recommendations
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
            download_authorized=True,
            download_rights_basis="permission",
            download_rights_status="approved",
            download_rights_reference="https://rights.example.test/permission",
            download_rights_scope="Worldwide direct website downloads",
            download_rights_reviewed_by=self.user,
            download_rights_reviewed_at=timezone.now(),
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
        self.assertContains(response, "Download from MoviesHub")
        self.assertNotContains(response, "Open Telegram to download")
        self.assertNotContains(response, "Verify Telegram to unlock")
        self.assertNotContains(response, "Verify Telegram access")

    def test_guest_is_prompted_to_sign_in(self):
        response = self.client.get(reverse("movie_detail", args=[self.movie.pk]))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Sign in to download")

    def test_guests_can_browse_catalogue_and_search(self):
        catalogue = self.client.get(reverse("video_list"))
        search = self.client.get(reverse("search_movies"), {"q": "Example", "ai": "0"})

        self.assertEqual(catalogue.status_code, 200)
        self.assertEqual(search.status_code, 200)
        self.assertContains(catalogue, "Movie Library")
        self.assertContains(search, self.movie.title)

    def test_public_catalogue_and_search_apply_explicit_filters(self):
        self.movie.content_type = "anime"
        self.movie.genres = "Sci-Fi, Adventure"
        self.movie.language = "Japanese"
        self.movie.quality = "1080p"
        self.movie.year = 2022
        self.movie.save()

        catalogue = self.client.get(
            reverse("video_list"),
            {"content_type": "anime", "genre": "Sci-Fi", "language": "Japanese", "quality": "1080p", "year": "2022"},
        )
        search = self.client.get(
            reverse("search_movies"),
            {"q": "Example", "ai": "0", "content_type": "anime", "genre": "Sci-Fi", "year_from": "2020", "year_to": "2024"},
        )

        self.assertContains(catalogue, self.movie.title)
        self.assertContains(search, self.movie.title)

    def test_download_queue_cannot_be_started_with_get(self):
        self.client.force_login(self.user)
        response = self.client.get(reverse("download_movie", args=[self.movie.pk]))
        self.assertEqual(response.status_code, 405)

    def test_direct_stream_endpoint_rejects_titles_without_distribution_rights(self):
        self.movie.download_authorized = False
        self.movie.download_rights_basis = ""
        self.movie.save(update_fields=["download_authorized", "download_rights_basis"])
        self.client.force_login(self.user)

        response = self.client.get(reverse("website_download", args=[self.movie.pk]))

        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("movie_detail", args=[self.movie.pk]), response.url)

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

        response = self.client.post(reverse("download_movie", args=[self.movie.pk]))

        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("download_job_progress", args=[self.movie.pk, UUID(JOB_ID)]), response.url)
        mock_post.assert_called_once()

        progress_response = self.client.get(response.url)
        self.assertEqual(progress_response.status_code, 200)
        self.assertContains(progress_response, "preparing this approved file")

    @override_settings(
        TELEGRAM_LOCAL_API_ENABLED=True,
        TELEGRAM_DOWNLOAD_GATEWAY_ENABLED=True,
        TELEGRAM_DOWNLOAD_GATEWAY_URL="http://telegram-gateway.internal",
        TELEGRAM_DOWNLOAD_GATEWAY_TOKEN="test-gateway-token",
    )
    @patch("coremovieshub.views.movies.requests.post")
    def test_title_without_rights_approval_cannot_be_queued(self, mock_post):
        self.movie.download_authorized = False
        self.movie.download_rights_basis = ""
        self.movie.save(update_fields=["download_authorized", "download_rights_basis"])
        self.client.force_login(self.user)

        response = self.client.post(reverse("download_movie", args=[self.movie.pk]))

        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("movie_detail", args=[self.movie.pk]), response.url)
        mock_post.assert_not_called()

    def test_user_can_update_personal_library_and_view_own_entries(self):
        self.client.force_login(self.user)
        response = self.client.post(
            reverse("update_library_status", args=[self.movie.pk]),
            {"status": "watching", "next": reverse("movie_detail", args=[self.movie.pk])},
        )

        self.assertEqual(response.status_code, 302)
        self.assertTrue(
            self.user.library_entries.filter(movie=self.movie, status="watching").exists()
        )
        library_response = self.client.get(reverse("my_library"))
        self.assertEqual(library_response.status_code, 200)
        self.assertContains(library_response, self.movie.title)
        self.assertContains(library_response, "Currently Watching")

    def test_want_to_watch_uses_existing_watchlist(self):
        self.client.force_login(self.user)
        self.client.post(
            reverse("update_library_status", args=[self.movie.pk]),
            {"status": "want_to_watch"},
        )
        self.assertTrue(self.user.watchlist_set.filter(movie=self.movie).exists())

    def test_not_interested_titles_are_excluded_from_personal_recommendations(self):
        self.client.force_login(self.user)
        self.client.post(
            reverse("update_library_status", args=[self.movie.pk]),
            {"status": "not_interested"},
        )

        recommendations = get_personalized_recommendations(self.user)
        self.assertNotIn(self.movie, recommendations)

