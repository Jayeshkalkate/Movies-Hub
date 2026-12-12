from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from coremovieshub.models import Category, TelegramChannel, TelegramMovie


class DownloadRightsReviewTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.staff = User.objects.create_user(username="rights-admin", password="strong-password-123", is_staff=True)
        self.category = Category.objects.create(name="Drama")
        self.channel = TelegramChannel.objects.create(name="Internal source", chat_id="-1001234567890", category=self.category)
        self.movie = TelegramMovie.objects.create(title="Rights Review Example", channel=self.channel, telegram_file_id="file-id")
        self.client.force_login(self.staff)

    def test_new_titles_are_not_auto_approved_for_website_downloads(self):
        # This also covers titles created by the Telegram ingestion path because
        # it creates TelegramMovie records without setting rights fields.
        movie = TelegramMovie.objects.create(
            title="Newly Ingested Example",
            channel=self.channel,
            telegram_file_id="new-file-id",
        )
        self.assertEqual(movie.download_rights_status, "not_reviewed")
        self.assertFalse(movie.download_authorized)
        self.assertFalse(movie.download_rights_verified)
        self.assertFalse(movie.has_download)

    def test_dashboard_shows_rights_review_queue(self):
        response = self.client.get(reverse("admin_dashboard"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Website Download Rights")
        self.assertContains(response, self.movie.title)

    def test_manage_movies_shows_status_and_review_action(self):
        response = self.client.get(reverse("movie_management"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Download rights")
        self.assertContains(response, "Not reviewed")
        self.assertContains(response, reverse("review_movie_rights", args=[self.movie.pk]))

    def test_admin_can_approve_with_required_evidence_and_scope(self):
        response = self.client.post(reverse("review_movie_rights", args=[self.movie.pk]), {
            "decision": "approve",
            "rights_basis": "permission",
            "evidence_reference": "https://rights.example.test/permission-123",
            "distribution_scope": "Worldwide direct website downloads",
            "valid_until": (timezone.localdate() + timedelta(days=90)).isoformat(),
            "reviewer_notes": "Checked signed permission for online downloadable distribution.",
        })
        self.assertRedirects(response, reverse("movie_management"))
        self.movie.refresh_from_db()
        self.assertEqual(self.movie.download_rights_status, "approved")
        self.assertTrue(self.movie.download_authorized)
        self.assertEqual(self.movie.download_rights_reviewed_by, self.staff)
        self.assertIsNotNone(self.movie.download_rights_reviewed_at)
        self.assertTrue(self.movie.download_rights_verified)

    def test_bulk_approval_applies_only_to_selected_movies_with_evidence(self):
        second_movie = TelegramMovie.objects.create(
            title="Second Rights Review Example",
            channel=self.channel,
            telegram_file_id="second-file-id",
        )
        response = self.client.post(reverse("bulk_review_movie_rights"), {
            "movie_ids": [str(self.movie.pk), str(second_movie.pk)],
            "decision": "approve",
            "rights_basis": "permission",
            "evidence_reference": "https://rights.example.test/batch-permission",
            "distribution_scope": "Worldwide website downloads for the listed titles",
            "valid_until": (timezone.localdate() + timedelta(days=90)).isoformat(),
            "reviewer_notes": "Evidence reviewed for each selected title.",
        })
        self.assertRedirects(response, reverse("movie_management"))
        for movie in (self.movie, second_movie):
            movie.refresh_from_db()
            self.assertEqual(movie.download_rights_status, "approved")
            self.assertTrue(movie.download_authorized)
            self.assertEqual(movie.download_rights_reviewed_by, self.staff)

    def test_bulk_approval_without_evidence_does_not_enable_downloads(self):
        response = self.client.post(reverse("bulk_review_movie_rights"), {
            "movie_ids": [str(self.movie.pk)],
            "decision": "approve",
            "rights_basis": "permission",
            "evidence_reference": "",
            "distribution_scope": "Worldwide",
        })
        self.assertRedirects(response, reverse("movie_management"))
        self.movie.refresh_from_db()
        self.assertFalse(self.movie.download_authorized)
        self.assertEqual(self.movie.download_rights_status, "not_reviewed")

    def test_approval_without_evidence_does_not_enable_downloads(self):
        response = self.client.post(reverse("review_movie_rights", args=[self.movie.pk]), {
            "decision": "approve", "rights_basis": "permission",
            "evidence_reference": "", "distribution_scope": "Worldwide",
        })
        self.assertEqual(response.status_code, 200)
        self.movie.refresh_from_db()
        self.assertFalse(self.movie.download_authorized)
        self.assertEqual(self.movie.download_rights_status, "not_reviewed")

    def test_expired_permission_never_authorizes_download(self):
        self.movie.download_authorized = True
        self.movie.download_rights_status = "approved"
        self.movie.download_rights_basis = "permission"
        self.movie.download_rights_reference = "https://rights.example.test/permission-123"
        self.movie.download_rights_scope = "Worldwide direct website downloads"
        self.movie.download_rights_valid_until = timezone.localdate() - timedelta(days=1)
        self.movie.save()
        self.assertFalse(self.movie.download_rights_verified)
        self.assertEqual(self.movie.download_rights_effective_status, "expired")

    def test_rejection_requires_a_reason_and_disables_downloads(self):
        response = self.client.post(reverse("review_movie_rights", args=[self.movie.pk]), {"decision": "reject"})
        self.assertEqual(response.status_code, 200)
        self.movie.refresh_from_db()
        self.assertFalse(self.movie.download_authorized)

        response = self.client.post(reverse("review_movie_rights", args=[self.movie.pk]), {
            "decision": "reject", "reviewer_notes": "No redistribution permission was supplied.",
        })
        self.assertRedirects(response, reverse("movie_management"))
        self.movie.refresh_from_db()
        self.assertEqual(self.movie.download_rights_status, "rejected")
        self.assertFalse(self.movie.download_authorized)
