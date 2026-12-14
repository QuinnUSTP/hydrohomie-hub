from django.contrib import admin
from django.urls import include, path
from monitor.auth_views import (
    AuthenticatorSetupView,
    OTPLoginView,
    OTPVerifyView,
)

urlpatterns = [
    path("admin/login/", OTPLoginView.as_view(), name="admin-login"),
    path("admin/", admin.site.urls),
    path("api/", include("monitor.api_urls")),
    path("accounts/login/", OTPLoginView.as_view(), name="login"),
    path("accounts/otp/setup/", AuthenticatorSetupView.as_view(), name="otp-setup"),
    path("accounts/otp/verify/", OTPVerifyView.as_view(), name="otp-verify"),
    path("accounts/", include("django.contrib.auth.urls")),
    path("", include("monitor.urls")),
]