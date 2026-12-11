from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from coremovieshub.forms import CustomUserCreationForm
from coremovieshub.models import TelegramMovie


@override_settings(CONTENT_ACCESS_CONSENT_VERSION="2026-12-11")
class MoviesHubMediaAccessTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username="mediauser",
            password="SafePassword123!",
        )
        self.movie = TelegramMovie.objects.create(
            title="Sample Licensed Video",
            content_file=SimpleUploadedFile(
                "sample.mp4",
                b"0123456789abcdef",
                content_type="video/mp4",
            ),
            file_size_bytes=16,
            file_size="16 B",
        )

    def tearDown(self):
        if self.movie.content_file:
            self.movie.content_file.delete(save=False)

    def test_registration_form_requires_content_access_consent(self):
        form = CustomUserCreationForm()
        self.assertIn("content_access_consent", form.fields)
        self.assertTrue(form.fields["content_access_consent"].required)

    def test_media_route_redirects_existing_user_to_consent_page(self):
        self.client.force_login(self.user)
        response = self.client.get(reverse("stream_movie", args=[self.movie.pk]))
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("content_access_consent"), response["Location"])

    def test_user_can_accept_consent_and_stream_byte_range(self):
        self.client.force_login(self.user)
        response = self.client.post(
            reverse("content_access_consent"),
            {"accept_terms": "on", "next": reverse("stream_movie", args=[self.movie.pk])},
        )
        self.assertEqual(response.status_code, 302)
        self.user.refresh_from_db()
        self.assertTrue(self.user.content_access_consent)
        self.assertEqual(self.user.content_access_consent_version, "2026-12-11")
        self.assertIsNotNone(self.user.content_access_consent_at)

        response = self.client.get(
            reverse("stream_movie", args=[self.movie.pk]),
            HTTP_RANGE="bytes=3-7",
        )
        self.assertEqual(response.status_code, 206)
        self.assertEqual(response["Content-Range"], "bytes 3-7/16")
        self.assertEqual(b"".join(response.streaming_content), b"34567")
        response.close()

    def test_user_can_withdraw_content_access_consent(self):
        self.user.content_access_consent = True
        self.user.content_access_consent_version = "2026-12-11"
        self.user.save(update_fields=["content_access_consent", "content_access_consent_version"])
        self.client.force_login(self.user)
        response = self.client.post(
            reverse("content_access_consent"),
            {"action": "withdraw"},
        )
        self.assertEqual(response.status_code, 302)
        self.user.refresh_from_db()
        self.assertFalse(self.user.content_access_consent)
        self.assertIsNone(self.user.content_access_consent_at)

    def test_movies_without_a_telegram_channel_can_have_platform_media(self):
        self.assertIsNone(self.movie.channel)
        self.assertTrue(self.movie.has_platform_media)
