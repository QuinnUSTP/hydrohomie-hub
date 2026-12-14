import uuid

from django.contrib import messages
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect
from django.template.loader import render_to_string
from django.views import View
from django.views.generic import TemplateView

from . import rescue
from .help_models import HelpRequest
from .models import AuditLog
from .roles import OperatorRequiredMixin, ViewerRequiredMixin

TEST_LAT, TEST_LON = 8.49634, 124.63971


class RescueView(ViewerRequiredMixin, TemplateView):
    template_name = "monitor/rescue.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update(rescue.build_context())
        context["signature"] = rescue.signature(context["active"])
        context["alarm_kind"] = rescue.alarm_kind(context["active"])
        context["kinds"] = HelpRequest.Kind.choices
        return context


class RescueStateView(ViewerRequiredMixin, View):
    http_method_names = ["get"]

    def get(self, request):
        context = rescue.build_context()
        data = {
            "signature": rescue.signature(context["active"]),
            "alarm_kind": rescue.alarm_kind(context["active"]),
            "html": render_to_string("monitor/rescue_list.html", context, request=request),
        }
        response = JsonResponse(data)
        response["Cache-Control"] = "no-store"
        return response


class RescueAdvanceView(OperatorRequiredMixin, View):
    http_method_names = ["post"]

    def post(self, request, pk):
        get_object_or_404(HelpRequest, pk=pk)
        done = rescue.advance(pk, request.user, request.POST.get("current", ""))
        if not done and request.headers.get("X-Requested-With") != "fetch":
            messages.warning(request, "Someone else already updated this request.")
        return redirect("rescue")


class RescueTestView(OperatorRequiredMixin, View):
    http_method_names = ["post"]

    def post(self, request):
        kind = request.POST.get("kind", "")
        if kind not in HelpRequest.Kind.values:
            kind = HelpRequest.Kind.TRAPPED.value
        HelpRequest.objects.create(
            public_id=f"test-{uuid.uuid4().hex[:16]}", kind=kind,
            resident_name="Test resident",
            message="This is a test. Nobody needs help.",
            latitude=TEST_LAT, longitude=TEST_LON, accuracy_m=15,
            location_source="test", is_test=True)
        AuditLog.objects.create(
            user=request.user, username=request.user.get_username(),
            action="Sent test help request", target=kind)
        return redirect("rescue")
