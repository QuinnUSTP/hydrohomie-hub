from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse
from django_otp.oath import totp
from django_otp.plugins.otp_static.models import StaticDevice, StaticToken
from django_otp.plugins.otp_totp.models import TOTPDevice

from .audit import AuditLog
from .auth_views import backup_code_verifier
from .roles import ADMIN, OPERATOR, set_role

User = get_user_model()
PASSWORD = "Str0ng-pass-phrase-77"


def create_user(username, role):
    user = User.objects.create_user(username)
    user.set_password(PASSWORD)
    user.save()
    set_role(user, role)
    return user


def make_admin(username="admin"):
    user = create_user(username, ADMIN)
    device = TOTPDevice.objects.create(user=user, name="Authenticator", confirmed=True)
    return user, device


def code_for(device):
    return f"{totp(device.bin_key, step=device.step, t0=device.t0, digits=device.digits):0{device.digits}d}"


def wrong_code(device):
    return f"{(int(code_for(device)) + 1) % (10 ** device.digits):0{device.digits}d}"


class AuthenticatorLoginTests(TestCase):
    def test_password_alone_does_not_log_in_admin_and_setup_is_forced(self):
        user = create_user("new-admin", ADMIN)
        response = self.client.post(reverse("login"), {"username": user.username, "password": PASSWORD})
        self.assertRedirects(response, reverse("otp-setup"), fetch_redirect_response=False)
        self.assertNotIn("_auth_user_id", self.client.session)
        self.assertRedirects(
            self.client.get(reverse("dashboard")), reverse("otp-setup"), fetch_redirect_response=False
        )
        self.assertRedirects(
            self.client.get("/admin/"), reverse("otp-setup"), fetch_redirect_response=False
        )
        setup = self.client.get(reverse("otp-setup"))
        self.assertContains(setup, "HydroHomie")
        self.assertContains(setup, "Manual key")
        self.assertContains(setup, "data:image/svg+xml;base64,")

    def test_correct_code_completes_admin_login(self):
        user, device = make_admin()
        response = self.client.post(reverse("login"), {"username": user.username, "password": PASSWORD})
        self.assertRedirects(response, reverse("otp-verify"), fetch_redirect_response=False)
        self.assertNotIn("_auth_user_id", self.client.session)
        self.assertRedirects(
            self.client.post(reverse("otp-setup"), {"token": "000000"}),
            reverse("otp-verify"),
            fetch_redirect_response=False,
        )
        response = self.client.post(reverse("otp-verify"), {"token": code_for(device)})
        self.assertRedirects(response, reverse("dashboard"), fetch_redirect_response=False)
        self.assertEqual(self.client.get(reverse("dashboard")).status_code, 200)

    def test_wrong_code_is_audited_and_counts_toward_axes_lockout(self):
        user, device = make_admin()
        with override_settings(
            AXES_ENABLED=True,
            AXES_FAILURE_LIMIT=2,
            AXES_LOCKOUT_PARAMETERS=["username"],
            AUTHENTICATION_BACKENDS=[
                "axes.backends.AxesStandaloneBackend",
                "django.contrib.auth.backends.ModelBackend",
            ],
        ):
            self.client.post(reverse("login"), {"username": user.username, "password": PASSWORD})
            for _ in range(2):
                response = self.client.post(reverse("otp-verify"), {"token": wrong_code(device)})
            self.assertEqual(response.status_code, 429)
            self.assertEqual(
                AuditLog.objects.filter(action="Authenticator code failed").count(), 2
            )

    def test_backup_code_is_consumed_after_one_use(self):
        user, device = make_admin()
        backup_device = StaticDevice.objects.create(user=user, name="Backup", confirmed=True)
        token = "A1B2C3D4E5F60708"
        StaticToken.objects.create(
            device=backup_device, token=backup_code_verifier(token)
        )
        self.client.post(reverse("login"), {"username": user.username, "password": PASSWORD})
        self.assertEqual(
            self.client.post(reverse("otp-verify"), {"token": token}).status_code, 302
        )
        self.assertFalse(StaticToken.objects.filter(device=backup_device).exists())
        self.client.post(reverse("logout"))
        self.client.post(reverse("login"), {"username": user.username, "password": PASSWORD})
        response = self.client.post(reverse("otp-verify"), {"token": token})
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_non_admin_role_login_does_not_require_otp(self):
        user = create_user("operator", OPERATOR)
        response = self.client.post(reverse("login"), {"username": user.username, "password": PASSWORD})
        self.assertRedirects(response, reverse("dashboard"), fetch_redirect_response=False)
        self.assertEqual(self.client.get(reverse("dashboard")).status_code, 200)

    def test_admin_panel_requires_otp_verification(self):
        user, device = make_admin()
        response = self.client.post("/admin/login/", {
            "username": user.username, "password": PASSWORD, "next": "/admin/"
        })
        self.assertRedirects(response, reverse("otp-verify"), fetch_redirect_response=False)
        self.assertNotIn("_auth_user_id", self.client.session)
        self.assertRedirects(
            self.client.get("/admin/"), reverse("otp-verify"), fetch_redirect_response=False
        )

        self.client.post(reverse("otp-verify"), {"token": code_for(device)})
        self.assertEqual(self.client.get("/admin/").status_code, 200)

        self.client.logout()
        self.client.force_login(user)
        response = self.client.get("/admin/")
        self.assertRedirects(response, reverse("otp-verify"), fetch_redirect_response=False)

    def test_setup_confirmation_shows_eight_backup_codes_once(self):
        user = create_user("new-admin", ADMIN)
        self.client.post(reverse("login"), {"username": user.username, "password": PASSWORD})
        setup_response = self.client.get(reverse("otp-setup"))
        self.assertEqual(setup_response.status_code, 200, setup_response.get("Location"))
        device = TOTPDevice.objects.get(user=user, confirmed=False)
        response = self.client.post(reverse("otp-setup"), {"token": code_for(device)})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Cache-Control"], "no-store")
        codes = response.context["codes"]
        self.assertEqual(len(codes), 8)
        self.assertNotIn("otp_backup_codes_once", self.client.session)
        stored_codes = list(StaticToken.objects.filter(
            device__user=user
        ).values_list("token", flat=True))
        self.assertEqual(len(stored_codes), 8)
        self.assertNotIn(codes[0], stored_codes)
        self.assertTrue(AuditLog.objects.filter(action="Authenticator enrolled").exists())

    def test_reset_command_removes_devices_and_is_audited(self):
        user, _device = make_admin()
        call_command("reset_authenticator", user.username)
        self.assertFalse(TOTPDevice.objects.filter(user=user).exists())
        self.assertFalse(StaticDevice.objects.filter(user=user).exists())
        self.assertTrue(AuditLog.objects.filter(action="Authenticator reset", user=user).exists())
