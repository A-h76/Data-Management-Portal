from datetime import timedelta

from django.contrib.auth.tokens import default_token_generator
from django.core import mail
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode
from rest_framework.test import APIClient

from apitester.models import LoginAttempt, User


class LoginLockoutTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = User.objects.create_user(
            email="locktest@example.com", password="correctpass123"
        )

    def _bad_login(self):
        return self.client.post(
            reverse("apitester:login"),
            {"email": "locktest@example.com", "password": "wrongpass"},
        )

    def _good_login(self):
        return self.client.post(
            reverse("apitester:login"),
            {"email": "locktest@example.com", "password": "correctpass123"},
        )

    def test_five_failures_do_not_lock(self):
        response = None
        for _ in range(5):
            response = self._bad_login()

        self.assertEqual(response.status_code, 401)
        self.assertNotIn("Too many failed attempts", str(response.data))

        attempt = LoginAttempt.objects.get(email="locktest@example.com")
        self.assertEqual(attempt.failed_count, 5)
        self.assertIsNone(attempt.locked_until)

    def test_sixth_failure_locks_for_a_minute(self):
        response = None
        for _ in range(6):
            response = self._bad_login()

        self.assertEqual(response.status_code, 401)
        self.assertIn("Too many failed attempts", str(response.data))

        attempt = LoginAttempt.objects.get(email="locktest@example.com")
        self.assertIsNotNone(attempt.locked_until)
        self.assertEqual(attempt.failed_count, 0)

    def test_locked_out_rejects_even_correct_password(self):
        for _ in range(6):
            self._bad_login()

        response = self._good_login()
        self.assertEqual(response.status_code, 401)
        self.assertIn("Too many failed attempts", str(response.data))

    def test_lock_expiry_allows_retry_and_resets(self):
        for _ in range(6):
            self._bad_login()

        attempt = LoginAttempt.objects.get(email="locktest@example.com")
        attempt.locked_until = timezone.now() - timedelta(seconds=1)
        attempt.save(update_fields=["locked_until"])

        response = self._good_login()
        self.assertEqual(response.status_code, 200)
        self.assertIn("access", response.data)
        self.assertFalse(
            LoginAttempt.objects.filter(email="locktest@example.com").exists()
        )

    def test_successful_login_resets_counter(self):
        for _ in range(3):
            self._bad_login()

        response = self._good_login()
        self.assertEqual(response.status_code, 200)
        self.assertFalse(
            LoginAttempt.objects.filter(email="locktest@example.com").exists()
        )


class PasswordResetTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = User.objects.create_user(
            email="resettest@example.com", password="oldpass123"
        )

    def test_password_reset_sends_email(self):
        response = self.client.post(
            reverse("apitester:password_reset"),
            {"email": "resettest@example.com"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("resettest@example.com", mail.outbox[0].to)
        self.assertIn("reset your", mail.outbox[0].subject.lower())

    def test_password_reset_unknown_email_sends_no_email(self):
        response = self.client.post(
            reverse("apitester:password_reset"),
            {"email": "nobody@example.com"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(mail.outbox), 0)

    def test_full_reset_flow_changes_password(self):
        uid = urlsafe_base64_encode(force_bytes(self.user.pk))
        token = default_token_generator.make_token(self.user)

        response = self.client.post(
            reverse("apitester:password_reset_confirm"),
            {
                "uid": uid,
                "token": token,
                "new_password1": "brandnewpass456",
                "new_password2": "brandnewpass456",
            },
        )
        self.assertEqual(response.status_code, 200)

        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("brandnewpass456"))

    def test_reset_confirm_invalid_token_rejected(self):
        uid = urlsafe_base64_encode(force_bytes(self.user.pk))
        response = self.client.post(
            reverse("apitester:password_reset_confirm"),
            {
                "uid": uid,
                "token": "not-a-real-token",
                "new_password1": "brandnewpass456",
                "new_password2": "brandnewpass456",
            },
        )
        self.assertEqual(response.status_code, 400)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("oldpass123"))
