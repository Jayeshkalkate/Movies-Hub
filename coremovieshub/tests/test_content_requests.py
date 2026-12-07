from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from coremovieshub.models import ContentRequest


User = get_user_model()


@override_settings(TELEGRAM_BOT_TOKEN="", DEFAULT_FROM_EMAIL="noreply@example.test")
class ContentRequestFlowTests(TestCase):
    def setUp(self):
        self.member = User.objects.create_user(
            username="member_one", password="strong-test-password", email="member@example.test"
        )
        self.staff = User.objects.create_user(
            username="staff_one", password="strong-test-password", is_staff=True
        )

    @patch("coremovieshub.views.content_requests.notify_content_requester")
    def test_member_can_submit_request_and_view_progress(self, notify):
        self.client.force_login(self.member)
        response = self.client.post(reverse("create_content_request"), {
            "title": "Interstellar",
            "content_type": "movie",
            "release_year": "2014",
            "language": "English",
            "preferred_quality": "1080p",
            "reference_url": "",
            "details": "Original theatrical version",
        })
        self.assertRedirects(response, reverse("my_content_requests"))
        item = ContentRequest.objects.get(requester=self.member)
        self.assertEqual(item.status, ContentRequest.Status.NEW)
        self.assertGreaterEqual(item.due_at, timezone.now() + timedelta(hours=11, minutes=59))
        notify.assert_called_once_with(item)
        self.assertContains(self.client.get(reverse("my_content_requests")), "Interstellar")

    def test_anonymous_member_is_sent_to_login(self):
        response = self.client.get(reverse("create_content_request"))
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("login"), response.url)

    @patch("coremovieshub.views.content_requests.notify_content_requester")
    def test_staff_can_update_status_and_trigger_requester_notification(self, notify):
        item = ContentRequest.objects.create(requester=self.member, title="The Matrix")
        self.client.force_login(self.staff)
        response = self.client.post(reverse("manage_content_request_detail", args=[item.pk]), {
            "status": ContentRequest.Status.SEARCHING,
            "staff_note": "Checking available sources",
            "published_movie": "",
        })
        self.assertRedirects(response, reverse("manage_content_request_detail", args=[item.pk]))
        item.refresh_from_db()
        self.assertEqual(item.status, ContentRequest.Status.SEARCHING)
        notify.assert_called_once_with(item)

    def test_non_staff_cannot_open_admin_queue(self):
        self.client.force_login(self.member)
        response = self.client.get(reverse("manage_content_requests"))
        self.assertEqual(response.status_code, 302)
