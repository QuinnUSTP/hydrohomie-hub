from django.contrib.auth.mixins import LoginRequiredMixin
from django.http import HttpResponse, HttpResponseBadRequest
from django.shortcuts import redirect
from django.utils.http import url_has_allowed_host_and_scheme
from django.views import View

from .models import UserPreference

VALID_THEMES = {choice for choice, _ in UserPreference.THEME_CHOICES}


def theme_for(user):
    if not getattr(user, "is_authenticated", False):
        return UserPreference.THEME_AUTO
    pref = UserPreference.objects.filter(user=user).only("theme").first()
    return pref.theme if pref else UserPreference.THEME_AUTO


def theme_context(request):
    return {"theme_pref": theme_for(getattr(request, "user", None))}


class ThemeSetView(LoginRequiredMixin, View):
    """Saves the signed-in user's theme. JS calls it with fetch and gets 204;
    without JS the form posts normally and is sent back to the page."""

    http_method_names = ["post"]

    def post(self, request):
        theme = request.POST.get("theme", "")
        if theme not in VALID_THEMES:
            return HttpResponseBadRequest("Unknown theme")
        UserPreference.objects.update_or_create(user=request.user, defaults={"theme": theme})
        if request.headers.get("X-Requested-With") == "fetch":
            return HttpResponse(status=204)
        nxt = request.POST.get("next", "")
        if not url_has_allowed_host_and_scheme(nxt, allowed_hosts={request.get_host()},
                                               require_https=request.is_secure()):
            nxt = "/dashboard/"
        return redirect(nxt)
