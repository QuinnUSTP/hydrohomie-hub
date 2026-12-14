from django.shortcuts import redirect

from .roles import ADMIN, role_of


PENDING_USER_SESSION_KEY = "otp_pending_user_id"
ALLOWED_UNVERIFIED_PATHS = {
    "/accounts/otp/setup/",
    "/accounts/otp/verify/",
    "/accounts/logout/",
}


class RequireAdminOTPMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        pending = request.session.get(PENDING_USER_SESSION_KEY)
        if pending:
            from django.contrib.auth import get_user_model

            pending_user = get_user_model().objects.filter(pk=pending).first()
            if pending_user is None or role_of(pending_user) != ADMIN:
                request.session.pop(PENDING_USER_SESSION_KEY, None)
                pending = None
        admin_user = (
            request.user
            if request.user.is_authenticated and role_of(request.user) == ADMIN
            else None
        )
        if pending or (admin_user and not request.user.is_verified()):
            if request.path_info not in ALLOWED_UNVERIFIED_PATHS and not request.path.startswith("/static/"):
                user_id = pending or admin_user.pk
                from django_otp.plugins.otp_totp.models import TOTPDevice

                has_device = TOTPDevice.objects.filter(
                    user_id=user_id, confirmed=True
                ).exists()
                return redirect("otp-verify" if has_device else "otp-setup")
        return self.get_response(request)
