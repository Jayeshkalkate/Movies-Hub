from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse

from coremovieshub.models import MembershipVerification, UserActivityEvent


@override_settings(
    MAIN_CHANNEL_ID=-1001234567890,
    TELEGRAM_BOT_TOKEN="test-token",
    MOVIESHUB_OWNER_USERNAME="staff",
    TELEGRAM_BOT_USERNAME="jaymovieshubbot",
)
class UserManagementTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.staff = User.objects.create_user(
            username="staff", password="staff-password-123", is_staff=True
        )
        self.member = User.objects.create_user(
            username="telegram_10001", password=None, is_active=True
        )
        self.membership = MembershipVerification.objects.create(
            user=self.member,
            telegram_id="10001",
            telegram_username="member_one",
            account_created_from_telegram=True,
            membership_status=True,
        )
        self.client.force_login(self.staff)

    def test_user_management_requires_staff(self):
        self.client.logout()
        user = get_user_model().objects.create_user("ordinary", password="pw")
        self.client.force_login(user)
        response = self.client.get(reverse("user_management"))
        self.assertIn(response.status_code, (302, 403))

    def test_staff_can_view_directory_and_detail(self):
        response = self.client.get(reverse("user_management"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "member_one")
        self.assertContains(response, "OWNER")
        self.assertContains(response, "ADMIN BOT")
        self.assertContains(response, "@jaymovieshubbot")

        response = self.client.get(
            reverse("user_management_detail", args=[self.membership.pk])
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Account actions")

    def test_pause_and_resume_account(self):
        url = reverse("user_management_action", args=[self.membership.pk])
        response = self.client.post(url, {"action": "pause"})
        self.assertEqual(response.status_code, 302)
        self.member.refresh_from_db()
        self.membership.refresh_from_db()
        self.assertFalse(self.member.is_active)
        self.assertTrue(self.membership.admin_paused)
        self.assertTrue(UserActivityEvent.objects.filter(
            user=self.member, event_type=UserActivityEvent.EventType.ADMIN_PAUSED
        ).exists())

        response = self.client.post(url, {"action": "resume"})
        self.assertEqual(response.status_code, 302)
        self.member.refresh_from_db()
        self.membership.refresh_from_db()
        self.assertTrue(self.member.is_active)
        self.assertFalse(self.membership.admin_paused)

    @patch("coremovieshub.views.user_management._fetch_channel_member")
    def test_staff_can_sync_existing_channel_member(self, fetch_member):
        fetch_member.return_value = (
            {"id": 20002, "first_name": "Asha", "username": "asha", "is_bot": False},
            "member",
            None,
        )
        response = self.client.post(
            reverse("add_existing_telegram_member"), {"telegram_id": "20002"}
        )
        self.assertEqual(response.status_code, 302)
        self.assertTrue(MembershipVerification.objects.filter(telegram_id="20002").exists())


    @patch("coremovieshub.views.user_management._kick_from_channel", return_value=True)
    def test_staff_can_remove_member_from_telegram_channel(self, kick):
        response = self.client.post(
            reverse("user_management_action", args=[self.membership.pk]),
            {"action": "remove_channel"},
        )
        self.assertEqual(response.status_code, 302)
        kick.assert_called_once_with("10001")
        self.membership.refresh_from_db()
        self.assertFalse(self.membership.membership_status)
        self.assertTrue(UserActivityEvent.objects.filter(
            user=self.member, event_type=UserActivityEvent.EventType.CHANNEL_REMOVED
        ).exists())

    def test_delete_removes_account_but_preserves_audit_snapshot(self):
        url = reverse("user_management_action", args=[self.membership.pk])
        response = self.client.post(url, {"action": "delete"})
        self.assertEqual(response.status_code, 302)
        self.assertFalse(get_user_model().objects.filter(pk=self.member.pk).exists())
        deletion_event = UserActivityEvent.objects.filter(
            event_type=UserActivityEvent.EventType.ADMIN_DELETED,
            target_username="Deleted account",
        ).first()
        self.assertIsNotNone(deletion_event)
        self.assertIsNone(deletion_event.user_id)

    def test_staff_cannot_manage_own_account(self):
        staff_membership = MembershipVerification.objects.create(user=self.staff)
        response = self.client.post(
            reverse("user_management_action", args=[staff_membership.pk]),
            {"action": "delete"},
        )
        self.assertEqual(response.status_code, 302)
        self.assertTrue(get_user_model().objects.filter(pk=self.staff.pk).exists())

    def test_configured_owner_is_protected_from_another_staff_account(self):
        owner = get_user_model().objects.create_user(
            username="jayesh_owner", password="owner-password-123", is_active=True
        )
        owner_membership = MembershipVerification.objects.create(user=owner)
        other_staff = get_user_model().objects.create_user(
            username="another_staff", password="another-staff-password", is_staff=True
        )
        self.client.force_login(other_staff)
        with override_settings(MOVIESHUB_OWNER_USERNAME="jayesh_owner"):
            response = self.client.post(
                reverse("user_management_action", args=[owner_membership.pk]),
                {"action": "delete"},
            )
        self.assertEqual(response.status_code, 302)
        self.assertTrue(get_user_model().objects.filter(pk=owner.pk).exists())
        self.assertTrue(MembershipVerification.objects.filter(pk=owner_membership.pk).exists())
