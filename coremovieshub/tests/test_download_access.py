from uuid import UUID

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from coremovieshub.services.personalized_recommendations import get_personalized_recommendations
from coremovieshub.models import (
    Category,
    MembershipVerification,
    TelegramChannel,
    TelegramMovie,
)


LEGACY_JOB_ID = UUID("de305d54-75b4-431b-adb2-eb6b9e546014")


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
            telegram_message_id=42,
            telegram_message_link="https://t.me/c/1234567890/42",
            telegram_file_id="authorized-source-file-id",
            download_authorized=True,
            download_rights_basis="permission",
            download_rights_status="approved",
            download_rights_reference="https://rights.example.test/permission",
            download_rights_scope="Worldwide Telegram channel distribution",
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
        self.assertContains(response, "Download on Telegram")
        self.assertNotContains(response, "Download in Background")
        self.assertNotContains(response, "Download from MoviesHub")
        self.assertNotContains(response, "Verify Telegram to unlock")
        self.assertNotContains(response, "Verify Telegram access")

    def test_guest_sees_direct_telegram_download_link(self):
        response = self.client.get(reverse("movie_detail", args=[self.movie.pk]))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Download on Telegram")
        self.assertContains(response, reverse("website_download", args=[self.movie.pk]))
        self.assertNotContains(response, "Sign in to download")

    def test_guest_can_open_the_approved_telegram_post_without_signing_in(self):
        response = self.client.get(reverse("website_download", args=[self.movie.pk]))

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, "https://t.me/c/1234567890/42")
        self.movie.refresh_from_db()
        self.assertEqual(self.movie.downloads, 1)

    def test_download_click_redirects_to_the_original_telegram_post(self):
        self.client.force_login(self.user)

        response = self.client.post(reverse("download_movie", args=[self.movie.pk]))

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, "https://t.me/c/1234567890/42")
        self.movie.refresh_from_db()
        self.assertEqual(self.movie.downloads, 1)  # click-through count, not a confirmed file transfer

    def test_download_click_uses_public_channel_permalink_when_username_is_known(self):
        self.channel.public_username = "movieshub_public"
        self.channel.save(update_fields=["public_username"])
        self.client.force_login(self.user)

        response = self.client.post(reverse("download_movie", args=[self.movie.pk]))

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, "https://t.me/movieshub_public/42")

    def test_download_click_does_not_need_a_bot_file_id(self):
        self.movie.telegram_file_id = ""
        self.movie.telegram_file_parts = []
        self.movie.save(update_fields=["telegram_file_id", "telegram_file_parts"])
        self.client.force_login(self.user)

        response = self.client.post(reverse("download_movie", args=[self.movie.pk]))

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, "https://t.me/c/1234567890/42")

    def test_legacy_website_download_endpoint_also_redirects_to_telegram(self):
        response = self.client.get(reverse("website_download", args=[self.movie.pk]))

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, "https://t.me/c/1234567890/42")

    def test_public_channel_username_builds_public_post_permalink(self):
        self.channel.public_username = "movieshub_public"
        self.channel.save(update_fields=["public_username"])
        self.movie.telegram_message_link = "https://t.me/c/1234567890/42"
        self.movie.save(update_fields=["telegram_message_link"])
        self.assertEqual(
            self.movie.get_telegram_message_url(),
            "https://t.me/movieshub_public/42",
        )

    def test_untrusted_stored_url_uses_a_derived_telegram_channel_link(self):
        self.movie.telegram_message_link = "https://attacker.example/download"
        self.movie.save(update_fields=["telegram_message_link"])

        self.assertEqual(
            self.movie.get_telegram_message_url(),
            "https://t.me/c/1234567890/42",
        )

    def test_unapproved_title_cannot_redirect_to_telegram(self):
        self.movie.download_authorized = False
        self.movie.download_rights_basis = ""
        self.movie.save(update_fields=["download_authorized", "download_rights_basis"])
        self.client.force_login(self.user)

        response = self.client.post(reverse("download_movie", args=[self.movie.pk]))

        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("movie_detail", args=[self.movie.pk]), response.url)
        self.movie.refresh_from_db()
        self.assertEqual(self.movie.downloads, 0)

    def test_website_only_scope_cannot_be_used_to_open_telegram(self):
        self.movie.download_rights_scope = "Worldwide website downloads only"
        self.movie.save(update_fields=["download_rights_scope"])
        self.client.force_login(self.user)

        response = self.client.post(reverse("download_movie", args=[self.movie.pk]))

        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("movie_detail", args=[self.movie.pk]), response.url)
        self.movie.refresh_from_db()
        self.assertEqual(self.movie.downloads, 0)

    def test_title_without_a_telegram_post_cannot_redirect(self):
        self.movie.telegram_message_id = None
        self.movie.telegram_message_link = ""
        self.movie.save(update_fields=["telegram_message_id", "telegram_message_link"])
        self.client.force_login(self.user)

        response = self.client.post(reverse("download_movie", args=[self.movie.pk]))

        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("movie_detail", args=[self.movie.pk]), response.url)

    def test_download_button_is_hidden_when_distribution_rights_are_not_verified(self):
        self.movie.download_authorized = False
        self.movie.save(update_fields=["download_authorized"])
        self.client.force_login(self.user)

        response = self.client.get(reverse("movie_detail", args=[self.movie.pk]))

        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "Download on Telegram")
        self.assertContains(response, "Download is disabled because distribution permission has not been approved")

    def test_download_queue_cannot_be_started_with_get(self):
        self.client.force_login(self.user)
        response = self.client.get(reverse("download_movie", args=[self.movie.pk]))
        self.assertEqual(response.status_code, 405)

    def test_legacy_progress_and_file_urls_redirect_to_telegram_without_streaming(self):
        self.client.force_login(self.user)

        progress = self.client.get(
            reverse("download_job_progress", args=[self.movie.pk, LEGACY_JOB_ID])
        )
        file_response = self.client.get(
            reverse("download_job_file", args=[self.movie.pk, LEGACY_JOB_ID])
        )
        status_response = self.client.get(
            reverse("download_job_status", args=[LEGACY_JOB_ID])
        )

        self.assertEqual(progress.status_code, 302)
        self.assertEqual(progress.url, "https://t.me/c/1234567890/42")
        self.assertEqual(file_response.status_code, 302)
        self.assertEqual(file_response.url, "https://t.me/c/1234567890/42")
        self.assertEqual(status_response.status_code, 410)
        self.assertEqual(status_response.json()["error"], "website_downloads_disabled")

    def test_homepage_featured_titles_are_selected_automatically(self):
        from coremovieshub.services.featured import get_homepage_featured_movies, update_featured_movies

        second = TelegramMovie.objects.create(
            title="Higher Engagement Title",
            channel=self.channel,
            views=250,
            rating=8.5,
            status="released",
        )
        self.movie.views = 10
        self.movie.save(update_fields=["views"])

        featured = get_homepage_featured_movies(limit=1)
        self.assertEqual(featured[0].pk, second.pk)

        update_featured_movies(limit=1)
        second.refresh_from_db()
        self.movie.refresh_from_db()
        self.assertTrue(second.is_featured)
        self.assertFalse(self.movie.is_featured)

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
