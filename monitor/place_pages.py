from django.contrib import messages
from django.contrib.messages.views import SuccessMessageMixin
from django.db.models import F, Value
from django.db.models.functions import Greatest
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse_lazy
from django.utils import timezone
from django.views import View
from django.views.generic import CreateView, DeleteView, ListView, UpdateView

from .forms import EvacuationCenterForm
from .models import AuditLog, EvacuationCenter
from .roles import OperatorRequiredMixin

NEAR_FULL_PERCENT = 80
STEPS = {"minus5": -5, "minus1": -1, "plus1": 1, "plus5": 5}


def fill_level(center):
    """Return (percent, bar width, bar colour class, is_full) for a center."""
    if center.capacity:
        percent = round(center.occupied * 100 / center.capacity)
    else:
        percent = 100
    full = center.occupied >= center.capacity
    if full:
        colour = "bg-danger"
    elif percent >= NEAR_FULL_PERCENT:
        colour = "bg-warning"
    else:
        colour = "bg-success"
    return percent, min(percent, 100), colour, full


class CenterListView(OperatorRequiredMixin, ListView):
    model = EvacuationCenter
    template_name = "monitor/center_list.html"
    context_object_name = "centers"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        centers = list(context["centers"])
        for center in centers:
            center.percent, center.width, center.bar, center.is_full = fill_level(center)
        context["centers"] = centers
        context["full_open_count"] = sum(1 for c in centers if c.is_full and c.is_open)
        return context


class CenterAdjustView(OperatorRequiredMixin, View):
    http_method_names = ["post"]

    def post(self, request, pk):
        center = get_object_or_404(EvacuationCenter, pk=pk)
        action = request.POST.get("action", "")
        if action in STEPS:
            EvacuationCenter.objects.filter(pk=pk).update(
                occupied=Greatest(F("occupied") + STEPS[action], Value(0)),
                updated_at=timezone.now(),
            )
        elif action == "toggle":
            now_open = not center.is_open
            EvacuationCenter.objects.filter(pk=pk).update(is_open=now_open, updated_at=timezone.now())
            AuditLog.objects.create(
                user=request.user, username=request.user.get_username(),
                action="Opened evacuation center" if now_open else "Closed evacuation center",
                target=center.name[:200])
            messages.success(request, f"{center.name} is now {'open' if now_open else 'closed'}.")
        else:
            messages.error(request, "Unknown action.")
        return redirect("centers")


class CenterCreateView(OperatorRequiredMixin, SuccessMessageMixin, CreateView):
    form_class = EvacuationCenterForm
    template_name = "monitor/form.html"
    success_url = reverse_lazy("centers")
    success_message = "Evacuation center added."
    extra_context = {"page_title": "Add evacuation center", "back_url": reverse_lazy("centers")}


class CenterUpdateView(OperatorRequiredMixin, SuccessMessageMixin, UpdateView):
    model = EvacuationCenter
    form_class = EvacuationCenterForm
    template_name = "monitor/form.html"
    success_url = reverse_lazy("centers")
    success_message = "Evacuation center updated."
    extra_context = {"page_title": "Edit evacuation center", "back_url": reverse_lazy("centers")}


class CenterDeleteView(OperatorRequiredMixin, DeleteView):
    model = EvacuationCenter
    template_name = "monitor/confirm_delete.html"
    success_url = reverse_lazy("centers")
    extra_context = {"back_url": reverse_lazy("centers")}
