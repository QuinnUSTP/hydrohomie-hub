from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from .models import UserPreference
from .roles import OPERATOR, set_role
from .test_auth_helpers import force_otp_login


class ThemePreferenceTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.operator = User.objects.create_user("operator", password="x-pass-123-long")
        set_role(self.operator, OPERATOR)
        self.admin = User.objects.create_user("boss", password="x-pass-123-long", is_staff=True)
        self.url = reverse("theme-set")

    def test_signed_out_cannot_save(self):
        response = self.client.post(self.url, {"theme": "dark"})
        self.assertEqual(response.status_code, 302)
        self.assertFalse(UserPreference.objects.exists())

    def test_get_is_not_allowed(self):
        self.client.force_login(self.operator)
        self.assertEqual(self.client.get(self.url).status_code, 405)

    def test_fetch_save_returns_204_and_persists(self):
        self.client.force_login(self.operator)
        response = self.client.post(self.url, {"theme": "dark"}, HTTP_X_REQUESTED_WITH="fetch")
        self.assertEqual(response.status_code, 204)
        self.assertEqual(UserPreference.objects.get(user=self.operator).theme, "dark")
        self.client.post(self.url, {"theme": "light"}, HTTP_X_REQUESTED_WITH="fetch")
        self.assertEqual(UserPreference.objects.get(user=self.operator).theme, "light")
        self.assertEqual(UserPreference.objects.count(), 1)

    def test_rejects_unknown_theme(self):
        self.client.force_login(self.operator)
        response = self.client.post(self.url, {"theme": "neon"})
        self.assertEqual(response.status_code, 400)
        self.assertFalse(UserPreference.objects.exists())

    def test_form_post_redirects_only_to_same_site(self):
        self.client.force_login(self.operator)
        response = self.client.post(self.url, {"theme": "auto", "next": "/dashboard/rescue/"})
        self.assertRedirects(response, "/dashboard/rescue/", fetch_redirect_response=False)
        response = self.client.post(self.url, {"theme": "auto", "next": "https://evil.example/"})
        self.assertRedirects(response, "/dashboard/", fetch_redirect_response=False)

    def test_page_renders_saved_theme_and_switch(self):
        UserPreference.objects.create(user=self.admin, theme="dark")
        force_otp_login(self.client, self.admin)
        html = self.client.get(reverse("dashboard")).content.decode()
        self.assertIn('data-theme-pref="dark"', html)
        self.assertIn('data-theme-choice="auto"', html)
        self.assertIn("js/theme.js", html)

    def test_default_is_auto(self):
        self.client.force_login(self.operator)
        html = self.client.get(reverse("dashboard")).content.decode()
        self.assertIn('data-theme-pref="auto"', html)

    def test_login_page_uses_browser_choice(self):
        html = self.client.get(reverse("login")).content.decode()
        self.assertIn('data-theme-source="local"', html)
        self.assertIn("theme-switch-floating", html)
