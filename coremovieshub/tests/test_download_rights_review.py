from datetime import timedelta
from unittest.mock import patch

from django.db import DatabaseError

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from coremovieshub.forms import DownloadRightsReviewForm
from coremovieshub.models import (
    Category, DownloadRightsReviewAudit, TelegramChannel, TelegramMovie,
)


class DownloadRightsReviewTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.staff = User.objects.create_user(username="rights-admin", password="strong-password-123", is_staff=True)
        self.category = Category.objects.create(name="Drama")
        self.channel = TelegramChannel.objects.create(name="Internal source", chat_id="-1001234567890", category=self.category)
        self.movie = TelegramMovie.objects.create(title="Rights Review Example", channel=self.channel, telegram_file_id="file-id")
        self.client.force_login(self.staff)

    def test_new_titles_are_not_auto_approved_for_telegram_distribution(self):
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
        self.assertContains(response, "Telegram Distribution Rights")
        self.assertContains(response, self.movie.title)

    def test_manage_movies_shows_status_and_review_action(self):
        response = self.client.get(reverse("movie_management"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Download rights")
        self.assertContains(response, "Not reviewed")
        self.assertContains(response, reverse("review_movie_rights", args=[self.movie.pk]))

    def test_bulk_approval_requires_explicit_telegram_confirmation_checkbox(self):
        response = self.client.get(reverse("movie_management"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(
            response,
            'const telegramConfirmationCheckbox = document.getElementById("bulkTelegramDistributionConfirmed");',
        )
        self.assertContains(response, 'name="telegram_distribution_confirmed" value="on" required')
        self.assertContains(response, "telegramConfirmationCheckbox.reportValidity();")
        self.assertContains(response, "The final confirmation dialog is an additional safeguard")

    def test_admin_can_approve_with_required_evidence_and_scope(self):
        response = self.client.post(reverse("review_movie_rights", args=[self.movie.pk]), {
            "decision": "approve",
            "rights_basis": "permission",
            "evidence_reference": "https://rights.example.test/permission-123",
            "distribution_scope": "Worldwide",
            "telegram_distribution_confirmed": "on",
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
        audit = DownloadRightsReviewAudit.objects.get(movie=self.movie)
        self.assertEqual(audit.decision, "approve")
        self.assertEqual(audit.reviewed_by, self.staff)
        self.assertEqual(audit.evidence_reference, "https://rights.example.test/permission-123")

    def test_approval_with_territory_only_scope_and_confirmation_records_telegram(self):
        form = DownloadRightsReviewForm({
            "decision": "approve",
            "rights_basis": "permission",
            "evidence_reference": "https://rights.example.test/permission-123",
            "distribution_scope": "Worldwide digital downloads",
            "telegram_distribution_confirmed": "on",
        })
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(
            form.cleaned_data["distribution_scope"],
            "Telegram channel distribution; Worldwide digital downloads",
        )

    def test_rights_review_form_accepts_iso_and_indian_day_first_expiry_dates(self):
        expiry = timezone.localdate() + timedelta(days=90)
        for raw_date in (
            expiry.isoformat(),
            expiry.strftime("%d-%m-%Y"),
            expiry.strftime("%d/%m/%Y"),
            expiry.strftime("%d.%m.%Y"),
        ):
            with self.subTest(valid_until=raw_date):
                form = DownloadRightsReviewForm({
                    "decision": "pending",
                    "valid_until": raw_date,
                })
                self.assertTrue(form.is_valid(), form.errors)
                self.assertEqual(form.cleaned_data["valid_until"], expiry)

    def test_approval_requires_explicit_telegram_distribution_confirmation(self):
        form = DownloadRightsReviewForm({
            "decision": "approve",
            "rights_basis": "permission",
            "evidence_reference": "https://rights.example.test/permission-123",
            "distribution_scope": "Worldwide",
        })
        self.assertFalse(form.is_valid())
        self.assertIn("telegram_distribution_confirmed", form.errors)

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
            "distribution_scope": "Worldwide",
            "telegram_distribution_confirmed": "on",
            "valid_until": (timezone.localdate() + timedelta(days=90)).isoformat(),
            "reviewer_notes": "Evidence reviewed for each selected title.",
        })
        self.assertRedirects(response, reverse("movie_management"))
        for movie in (self.movie, second_movie):
            movie.refresh_from_db()
            self.assertEqual(movie.download_rights_status, "approved")
            self.assertTrue(movie.download_authorized)
            self.assertEqual(movie.download_rights_reviewed_by, self.staff)


    def test_bulk_approval_without_telegram_confirmation_fails_closed(self):
        self.movie.download_rights_basis = "permission"
        self.movie.download_rights_reference = "https://rights.example.test/existing-permission"
        self.movie.download_rights_scope = "Worldwide"
        self.movie.save(update_fields=[
            "download_rights_basis", "download_rights_reference", "download_rights_scope",
        ])

        response = self.client.post(reverse("bulk_review_movie_rights"), {
            "movie_ids": [str(self.movie.pk)],
            "decision": "approve",
        }, follow=True)

        self.assertEqual(response.status_code, 200)
        self.movie.refresh_from_db()
        self.assertFalse(self.movie.download_authorized)
        self.assertEqual(self.movie.download_rights_status, "not_reviewed")
        self.assertContains(response, "Bulk review was not applied")
        self.assertContains(response, "telegram_distribution_confirmed")

    def test_bulk_approval_accepts_day_first_valid_until_date(self):
        self.movie.download_rights_basis = "permission"
        self.movie.download_rights_reference = "https://rights.example.test/existing-permission"
        self.movie.download_rights_scope = "Worldwide"
        self.movie.save(update_fields=[
            "download_rights_basis", "download_rights_reference", "download_rights_scope",
        ])
        expiry = timezone.localdate() + timedelta(days=90)

        response = self.client.post(reverse("bulk_review_movie_rights"), {
            "movie_ids": [str(self.movie.pk)],
            "decision": "approve",
            "telegram_distribution_confirmed": "on",
            "valid_until": expiry.strftime("%d-%m-%Y"),
        }, follow=True)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Bulk rights review complete")
        self.movie.refresh_from_db()
        self.assertEqual(self.movie.download_rights_valid_until, expiry)
        self.assertTrue(self.movie.download_authorized)

    def test_bulk_approval_reuses_existing_evidence_and_preserves_existing_scope(self):
        self.movie.download_rights_basis = "permission"
        self.movie.download_rights_reference = "https://rights.example.test/existing-permission"
        self.movie.download_rights_scope = "Worldwide"
        self.movie.save(update_fields=[
            "download_rights_basis", "download_rights_reference", "download_rights_scope",
        ])

        response = self.client.post(reverse("bulk_review_movie_rights"), {
            "movie_ids": [str(self.movie.pk)],
            "decision": "approve",
            "telegram_distribution_confirmed": "on",
        })

        self.assertRedirects(response, reverse("movie_management"))
        self.movie.refresh_from_db()
        self.assertEqual(self.movie.download_rights_status, "approved")
        self.assertTrue(self.movie.download_authorized)
        self.assertEqual(self.movie.download_rights_basis, "permission")
        self.assertEqual(self.movie.download_rights_reference, "https://rights.example.test/existing-permission")
        self.assertEqual(self.movie.download_rights_scope, "Telegram channel distribution; Worldwide")
        self.assertTrue(self.movie.download_rights_verified)

    def test_bulk_review_accepts_more_than_100_selected_movies(self):
        movies = [self.movie]
        movies.extend(
            TelegramMovie.objects.create(
                title=f"Bulk Rights Movie {index}",
                channel=self.channel,
                telegram_file_id=f"bulk-file-{index}",
            )
            for index in range(125)
        )
        response = self.client.post(reverse("bulk_review_movie_rights"), {
            "movie_ids": [str(movie.pk) for movie in movies],
            "decision": "pending",
            "reviewer_notes": "Evidence review still required.",
        })
        self.assertRedirects(response, reverse("movie_management"))
        self.assertEqual(
            TelegramMovie.objects.filter(pk__in=[movie.pk for movie in movies], download_rights_status="pending").count(),
            len(movies),
        )
        self.assertEqual(
            DownloadRightsReviewAudit.objects.filter(movie_id__in=[movie.pk for movie in movies]).count(),
            len(movies),
        )

    def test_select_all_matching_reviews_every_page_and_honors_exclusions(self):
        matching = [
            TelegramMovie.objects.create(
                title=f"CrossPage Batch {index}", channel=self.channel,
                category=self.category, telegram_file_id=f"cross-page-{index}",
            )
            for index in range(30)
        ]
        excluded = matching[4]
        response = self.client.post(reverse("bulk_review_movie_rights"), {
            "select_all_matching": "1",
            "selection_q": "CrossPage Batch",
            "selection_category": str(self.category.pk),
            "selection_rights_status": "",
            "exclude_movie_ids": [str(excluded.pk)],
            "decision": "pending",
            "reviewer_notes": "Waiting for title-specific rights evidence.",
        })
        self.assertRedirects(response, reverse("movie_management"))
        self.assertEqual(
            TelegramMovie.objects.filter(title__startswith="CrossPage Batch", download_rights_status="pending").count(),
            29,
        )
        excluded.refresh_from_db()
        self.assertEqual(excluded.download_rights_status, "not_reviewed")
        self.assertEqual(
            DownloadRightsReviewAudit.objects.filter(movie__title__startswith="CrossPage Batch").count(),
            29,
        )

    def test_bulk_review_preserves_movie_metadata_and_telegram_references(self):
        self.movie.views = 987
        self.movie.downloads = 23
        self.movie.tmdb_id = 424242
        self.movie.telegram_message_id = 7654321
        self.movie.telegram_file_id = "unchanged-telegram-file"
        self.movie.overview = "Metadata that must remain unchanged."
        self.movie.save()
        original = {
            "title": self.movie.title,
            "views": self.movie.views,
            "downloads": self.movie.downloads,
            "tmdb_id": self.movie.tmdb_id,
            "telegram_message_id": self.movie.telegram_message_id,
            "telegram_file_id": self.movie.telegram_file_id,
            "overview": self.movie.overview,
        }

        self.client.post(reverse("bulk_review_movie_rights"), {
            "movie_ids": [str(self.movie.pk)],
            "decision": "pending",
            "reviewer_notes": "Rights evidence still required.",
        })
        self.movie.refresh_from_db()
        for field, expected in original.items():
            self.assertEqual(getattr(self.movie, field), expected)

    def test_bulk_review_skips_malformed_title_and_reports_in_audit_counts(self):
        invalid = TelegramMovie.objects.create(
            title="Temporary Invalid Title", channel=self.channel, telegram_file_id="invalid-file",
        )
        TelegramMovie.objects.filter(pk=invalid.pk).update(title="")
        response = self.client.post(reverse("bulk_review_movie_rights"), {
            "movie_ids": [str(self.movie.pk), str(invalid.pk)],
            "decision": "pending",
            "reviewer_notes": "Pending rights evidence.",
        }, follow=True)
        self.assertEqual(response.status_code, 200)
        self.movie.refresh_from_db()
        invalid.refresh_from_db()
        self.assertEqual(self.movie.download_rights_status, "pending")
        self.assertEqual(invalid.download_rights_status, "not_reviewed")
        self.assertEqual(DownloadRightsReviewAudit.objects.filter(movie__in=[self.movie, invalid]).count(), 1)
        self.assertContains(response, "Selected: 2; succeeded: 1; skipped: 1; failed: 0")

    def test_bulk_review_database_error_rolls_back_movie_changes_and_audit_rows(self):
        with patch(
            "coremovieshub.views.admin.DownloadRightsReviewAudit.objects.bulk_create",
            side_effect=DatabaseError("simulated audit write failure"),
        ):
            response = self.client.post(reverse("bulk_review_movie_rights"), {
                "movie_ids": [str(self.movie.pk)],
                "decision": "pending",
                "reviewer_notes": "Pending evidence.",
            }, follow=True)
        self.assertEqual(response.status_code, 200)
        self.movie.refresh_from_db()
        self.assertEqual(self.movie.download_rights_status, "not_reviewed")
        self.assertFalse(self.movie.download_authorized)
        self.assertEqual(DownloadRightsReviewAudit.objects.count(), 0)
        self.assertContains(response, "Bulk review rolled back")

    def test_non_staff_cannot_access_bulk_review(self):
        User = get_user_model()
        member = User.objects.create_user(username="ordinary-member", password="strong-password-123")
        self.client.force_login(member)
        response = self.client.post(reverse("bulk_review_movie_rights"), {
            "movie_ids": [str(self.movie.pk)], "decision": "pending",
        })
        self.assertEqual(response.status_code, 302)
        self.movie.refresh_from_db()
        self.assertEqual(self.movie.download_rights_status, "not_reviewed")

    def test_bulk_approval_without_evidence_does_not_enable_downloads(self):
        response = self.client.post(reverse("bulk_review_movie_rights"), {
            "movie_ids": [str(self.movie.pk)],
            "decision": "approve",
            "rights_basis": "permission",
            "evidence_reference": "",
            "distribution_scope": "Worldwide",
            "telegram_distribution_confirmed": "on",
        })
        self.assertRedirects(response, reverse("movie_management"))
        self.movie.refresh_from_db()
        self.assertFalse(self.movie.download_authorized)
        self.assertEqual(self.movie.download_rights_status, "not_reviewed")

    def test_approval_without_evidence_does_not_enable_downloads(self):
        response = self.client.post(reverse("review_movie_rights", args=[self.movie.pk]), {
            "decision": "approve", "rights_basis": "permission",
            "evidence_reference": "", "distribution_scope": "Worldwide",
            "telegram_distribution_confirmed": "on",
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
        self.movie.download_rights_scope = "Worldwide Telegram channel distribution"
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
