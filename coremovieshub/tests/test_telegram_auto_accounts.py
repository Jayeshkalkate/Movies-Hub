from django.contrib.auth import get_user_model
from django.test import TestCase

from coremovieshub.models import MembershipVerification
from coremovieshub.services.account_access import can_access_telegram_content


class TelegramMembershipRemovalTests(TestCase):
    def test_website_account_does_not_need_telegram_membership(self):
        user = get_user_model().objects.create_user(
            username="website-user", password="strong-password-123"
        )
        self.assertTrue(can_access_telegram_content(user))

    def test_legacy_unverified_record_does_not_block_account(self):
        user = get_user_model().objects.create_user(
            username="legacy-user", password="strong-password-123"
        )
        MembershipVerification.objects.create(user=user, membership_status=False)
        self.assertTrue(can_access_telegram_content(user))

    def test_staff_pause_still_blocks_movieshub_access(self):
        user = get_user_model().objects.create_user(
            username="paused-user", password="strong-password-123"
        )
        MembershipVerification.objects.create(user=user, admin_paused=True)
        self.assertFalse(can_access_telegram_content(user))
