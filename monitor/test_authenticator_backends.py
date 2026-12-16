from django.test import TestCase, override_settings
from django.urls import reverse
from django_otp.plugins.otp_totp.models import TOTPDevice

from .roles import ADMIN
from .test_authenticator import PASSWORD, code_for, create_user, make_admin

TWO_BACKENDS = [
    "axes.backends.AxesStandaloneBackend",
    "django.contrib.auth.backends.ModelBackend",
]


@override_settings(AXES_ENABLED=True, AXES_LOCKOUT_PARAMETERS=["username"], AUTHENTICATION_BACKENDS=TWO_BACKENDS)
class MultipleBackendLoginTests(TestCase):
    def test_first_time_setup_signs_in_and_shows_backup_codes(self):
        user = create_user("new-admin", ADMIN)
        self.client.post(reverse("login"), {"username": user.username, "password": PASSWORD})
        self.client.get(reverse("otp-setup"))
        device = TOTPDevice.objects.get(user=user, confirmed=False)
        response = self.client.post(reverse("otp-setup"), {"token": code_for(device)})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.context["codes"]), 8)
        self.assertEqual(self.client.get(reverse("dashboard")).status_code, 200)

    def test_later_sign_in_with_a_code_completes(self):
        user, device = make_admin()
        self.client.post(reverse("login"), {"username": user.username, "password": PASSWORD})
        response = self.client.post(reverse("otp-verify"), {"token": code_for(device)})
        self.assertRedirects(response, reverse("dashboard"), fetch_redirect_response=False)
        self.assertEqual(self.client.get(reverse("dashboard")).status_code, 200)
