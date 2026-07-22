from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient

from apitester.models import User


class RegisterTests(TestCase):
    def setUp(self):
        self.client = APIClient()

    def test_register_success_returns_tokens(self):
        response = self.client.post(
            reverse("apitester:register"),
            {"email": "new@example.com", "password": "StrongPass123!", "name": "New"},
        )

        self.assertEqual(response.status_code, 201)
        self.assertIn("access", response.data)
        self.assertIn("refresh", response.data)
        self.assertEqual(response.data["user"]["email"], "new@example.com")
        self.assertTrue(User.objects.filter(email="new@example.com").exists())

    def test_register_duplicate_email_rejected(self):
        User.objects.create_user(email="dupe@example.com", password="whatever123")

        response = self.client.post(
            reverse("apitester:register"),
            {"email": "dupe@example.com", "password": "StrongPass123!"},
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(User.objects.filter(email="dupe@example.com").count(), 1)

    def test_register_weak_password_rejected(self):
        response = self.client.post(
            reverse("apitester:register"),
            {"email": "weak@example.com", "password": "123"},
        )

        self.assertEqual(response.status_code, 400)
        self.assertFalse(User.objects.filter(email="weak@example.com").exists())


class TokenRefreshTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = User.objects.create_user(
            email="refresh@example.com", password="correctpass123"
        )

    def test_refresh_returns_new_access_token(self):
        login = self.client.post(
            reverse("apitester:login"),
            {"email": "refresh@example.com", "password": "correctpass123"},
        )
        refresh_token = login.data["refresh"]

        response = self.client.post(
            reverse("apitester:token_refresh"), {"refresh": refresh_token}
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn("access", response.data)


class MeViewTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = User.objects.create_user(
            email="me@example.com", password="correctpass123", name="Me"
        )
        login = self.client.post(
            reverse("apitester:login"),
            {"email": "me@example.com", "password": "correctpass123"},
        )
        self.client.credentials(
            HTTP_AUTHORIZATION=f"Bearer {login.data['access']}"
        )

    def test_get_me_returns_profile(self):
        response = self.client.get(reverse("apitester:me"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["email"], "me@example.com")
        self.assertEqual(response.data["name"], "Me")

    def test_patch_me_updates_profile(self):
        response = self.client.patch(
            reverse("apitester:me"), {"phone": "555-1234"}
        )

        self.assertEqual(response.status_code, 200)
        self.user.refresh_from_db()
        self.assertEqual(self.user.phone, "555-1234")

    def test_patch_me_cannot_change_email(self):
        response = self.client.patch(
            reverse("apitester:me"), {"email": "changed@example.com"}
        )

        self.assertEqual(response.status_code, 200)
        self.user.refresh_from_db()
        self.assertEqual(self.user.email, "me@example.com")

    def test_unauthenticated_me_rejected(self):
        self.client.credentials()
        response = self.client.get(reverse("apitester:me"))
        self.assertEqual(response.status_code, 401)
