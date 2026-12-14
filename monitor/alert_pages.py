from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect
from django.utils import timezone
from django.views import View
from django.views.generic import TemplateView

from . import alert_approval
from .models import Alert
from .roles import OperatorRequiredMixin
from .sms import alert_recipients


class AlertQueueView(OperatorRequiredMixin, TemplateView):
    template_name = "monitor/alert_queue.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        alert_approval.process_due_alerts()
        now = timezone.now()
        pending = list(
            Alert.objects.filter(sms_state=Alert.SmsState.PENDING)
            .select_related("node")
            .order_by("auto_send_at")
        )
        for alert in pending:
            alert.recipient_count = alert_recipients(alert).count()
            left = (alert.auto_send_at - now).total_seconds() if alert.auto_send_at else 0
            alert.seconds_left = max(0, int(left))
            alert.message_length = len(alert.sms_message)
        recent = (
            Alert.objects.exclude(sms_state=Alert.SmsState.PENDING)
            .select_related("node", "reviewed_by")
            .order_by("-created_at")[:20]
        )
        context.update(
            pending=pending,
            recent=recent,
            limit=alert_approval.MAX_MESSAGE_LENGTH,
        )
        return context


class AlertSendView(OperatorRequiredMixin, View):
    http_method_names = ["post"]

    def post(self, request, pk):
        alert = get_object_or_404(Alert.objects.select_related("node"), pk=pk)
        try:
            done = alert_approval.approve(alert.pk, request.user, request.POST.get("message", ""))
        except ValueError as error:
            messages.error(request, str(error))
            return redirect("alert-queue")
        if done:
            messages.success(request, f"Alert for {alert.node.name} sent to residents.")
        else:
            messages.warning(request, "Someone else already handled this alert.")
        return redirect("alert-queue")


class AlertDismissView(OperatorRequiredMixin, View):
    http_method_names = ["post"]

    def post(self, request, pk):
        alert = get_object_or_404(Alert.objects.select_related("node"), pk=pk)
        if alert_approval.dismiss(alert.pk, request.user):
            messages.success(request, f"Alert for {alert.node.name} dismissed. No message was sent.")
        else:
            messages.warning(request, "Someone else already handled this alert.")
        return redirect("alert-queue")
