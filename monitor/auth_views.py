import base64
import hashlib
import hmac
import io
import secrets

import qrcode
from axes.handlers.proxy import AxesProxyHandler
from axes.helpers import get_lockout_response
from django.conf import settings
from django.contrib.auth import get_user_model, login
from django.contrib.auth.signals import user_login_failed
from django.contrib.auth.views import LoginView
from django.db import transaction
from django.shortcuts import redirect, render
from django.views import View
from django_otp import login as otp_login
from django_otp.plugins.otp_static.models import StaticDevice, StaticToken
from django_otp.plugins.otp_totp.models import TOTPDevice
from qrcode.image.svg import SvgPathImage

from .audit import record
from .auth_middleware import PENDING_USER_SESSION_KEY
from .roles import ADMIN, role_of

NEXT_URL_SESSION_KEY = "otp_next_url"
LOGIN_BACKEND = "django.contrib.auth.backends.ModelBackend"


def backup_code_verifier(code):
    digest = hmac.new(
        settings.SECRET_KEY.encode(),
        ("hydrohomie-backup:" + code.upper()).encode(),
        hashlib.sha256,
    ).digest()[:12]
    return base64.urlsafe_b64encode(digest).decode("ascii")


class OTPLoginView(LoginView):
    template_name = "registration/login.html"

    def form_valid(self, form):
        user = form.get_user()
        if role_of(user) != ADMIN:
            return super().form_valid(form)

        self.request.session.cycle_key()
        self.request.session[PENDING_USER_SESSION_KEY] = user.pk
        self.request.session[NEXT_URL_SESSION_KEY] = self.get_success_url()
        if TOTPDevice.objects.filter(user=user, confirmed=True).exists():
            return redirect("otp-verify")
        return redirect("otp-setup")


class OTPFlowView(View):
    def get_user(self, request):
        user_id = request.session.get(PENDING_USER_SESSION_KEY)
        if user_id:
            return get_user_model().objects.filter(pk=user_id).first()
        if request.user.is_authenticated:
            return request.user
        return None

    def complete_login(self, request, user, device):
        next_url = request.session.pop(NEXT_URL_SESSION_KEY, settings.LOGIN_REDIRECT_URL)
        if not request.user.is_authenticated or request.user.pk != user.pk:
            login(request, user, backend=LOGIN_BACKEND)
        otp_login(request, device)
        request.session.pop(PENDING_USER_SESSION_KEY, None)
        return next_url

    def finish_login(self, request, user, device):
        return redirect(self.complete_login(request, user, device))


class AuthenticatorSetupView(OTPFlowView):
    template_name = "monitor/otp_setup.html"

    def get_device(self, user):
        device = TOTPDevice.objects.filter(user=user, confirmed=True).first()
        if device:
            return device
        return TOTPDevice.objects.filter(user=user, confirmed=False).first() or TOTPDevice.objects.create(
            user=user, name="HydroHomie", confirmed=False
        )

    def render_setup(self, request, user, device, error=None):
        qr = qrcode.QRCode(box_size=5, border=2)
        qr.add_data(device.config_url)
        image = qr.make_image(image_factory=SvgPathImage)
        output = io.BytesIO()
        image.save(output)
        context = {
            "account_name": user.get_username(),
            "secret": base64.b32encode(device.bin_key).decode("ascii").rstrip("="),
            "qr_data": "data:image/svg+xml;base64," + base64.b64encode(output.getvalue()).decode("ascii"),
            "error": error,
        }
        response = render(request, self.template_name, context)
        response["Cache-Control"] = "no-store"
        return response

    def get(self, request):
        user = self.get_user(request)
        if not user or (request.session.get(PENDING_USER_SESSION_KEY) and role_of(user) != ADMIN):
            return redirect(settings.LOGIN_URL)
        if TOTPDevice.objects.filter(user=user, confirmed=True).exists():
            return redirect("otp-verify")
        device = self.get_device(user)
        return self.render_setup(request, user, device)

    def post(self, request):
        user = self.get_user(request)
        if not user or (request.session.get(PENDING_USER_SESSION_KEY) and role_of(user) != ADMIN):
            return redirect(settings.LOGIN_URL)
        if TOTPDevice.objects.filter(user=user, confirmed=True).exists():
            return redirect("otp-verify")
        credentials = {"username": user.get_username()}
        if AxesProxyHandler.is_locked(request, credentials):
            return get_lockout_response(request, credentials=credentials)
        device = TOTPDevice.objects.filter(user=user, confirmed=False).first()
        token = request.POST.get("token", "").strip()
        if not device or not device.verify_token(token):
            record(user, "Authenticator code failed")
            user_login_failed.send(
                sender=self.__class__, credentials=credentials, request=request
            )
            if AxesProxyHandler.is_locked(request, credentials):
                return get_lockout_response(request, credentials=credentials)
            device = device or self.get_device(user)
            return self.render_setup(request, user, device, "That code is not valid. Try again.")

        codes = [secrets.token_hex(8).upper() for _ in range(8)]
        with transaction.atomic():
            device.confirmed = True
            device.save(update_fields=["confirmed"])
            StaticDevice.objects.filter(user=user).delete()
            backup_device = StaticDevice.objects.create(
                user=user, name="Backup codes", confirmed=True
            )
            for code in codes:
                StaticToken.objects.create(
                    device=backup_device, token=backup_code_verifier(code)
                )
            record(user, "Authenticator enrolled")
        next_url = self.complete_login(request, user, device)
        response = render(
            request,
            "monitor/otp_backup_codes.html",
            {"codes": codes, "continue_url": next_url},
        )
        response["Cache-Control"] = "no-store"
        return response


class OTPVerifyView(OTPFlowView):
    template_name = "monitor/otp_verify.html"

    def dispatch(self, request, *args, **kwargs):
        self.user = self.get_user(request)
        if not self.user or (request.session.get(PENDING_USER_SESSION_KEY) and role_of(self.user) != ADMIN):
            return redirect(settings.LOGIN_URL)
        if not TOTPDevice.objects.filter(user=self.user, confirmed=True).exists():
            return redirect("otp-setup")
        return super().dispatch(request, *args, **kwargs)

    def get(self, request):
        return render(request, self.template_name)

    def post(self, request):
        username = self.user.get_username()
        credentials = {"username": username}
        if AxesProxyHandler.is_locked(request, credentials):
            return get_lockout_response(request, credentials=credentials)

        token = request.POST.get("token", "").strip()
        device = None
        for candidate in TOTPDevice.objects.filter(user=self.user, confirmed=True):
            if candidate.verify_token(token):
                device = candidate
                break
        if not device:
            for candidate in StaticDevice.objects.filter(user=self.user, confirmed=True):
                if candidate.verify_token(backup_code_verifier(token)):
                    device = candidate
                    break
        if device:
            return self.finish_login(request, self.user, device)

        record(self.user, "Authenticator code failed")
        user_login_failed.send(
            sender=self.__class__, credentials=credentials, request=request
        )
        if AxesProxyHandler.is_locked(request, credentials):
            return get_lockout_response(request, credentials=credentials)
        return render(request, self.template_name, {"error": "That code is not valid. Try again."})
