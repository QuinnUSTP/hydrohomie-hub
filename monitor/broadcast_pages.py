from django.contrib import messages
from django.shortcuts import redirect, render
from django.views import View

from . import broadcast
from .alert_approval import MAX_MESSAGE_LENGTH, clean_message
from .models import Announcement, AuditLog, SensorNode
from .roles import OperatorRequiredMixin
from .sms import sms_config_problem


def parse_zone(value):
    """Return a SensorNode, or None for all zones. Raises ValueError for a bad choice."""
    if value in (None, "", "all"):
        return None
    try:
        return SensorNode.objects.get(pk=int(value), is_active=True)
    except (ValueError, SensorNode.DoesNotExist):
        raise ValueError("Pick a zone from the list.") from None


class BroadcastView(OperatorRequiredMixin, View):
    template_name = "monitor/broadcast.html"

    def show(self, request, zone_value="all", message="", preview=None):
        context = {
            "zones": SensorNode.objects.filter(is_active=True).order_by("node_id"),
            "zone_value": str(zone_value),
            "message": message,
            "limit": MAX_MESSAGE_LENGTH,
            "preview": preview,
            "problem": sms_config_problem(),
        }
        return render(request, self.template_name, context)

    def get(self, request):
        message = ""
        pk = request.GET.get("announcement", "")
        if pk.isdigit():
            note = Announcement.objects.filter(pk=int(pk)).first()
            if note:
                message = " ".join(note.body.split())
        return self.show(request, "all", message)

    def post(self, request):
        step = request.POST.get("step", "preview")
        zone_value = request.POST.get("zone", "all")
        message = request.POST.get("message", "")
        if step == "edit":
            return self.show(request, zone_value, message)

        try:
            node = parse_zone(zone_value)
            body = clean_message(message)
        except ValueError as error:
            messages.error(request, str(error))
            return self.show(request, zone_value, message)

        if sms_config_problem():
            return self.show(request, zone_value, body)

        resident_ids = list(broadcast.recipients(node).values_list("pk", flat=True))
        count = len(resident_ids)
        if count == 0:
            messages.error(request, "No residents with SMS turned on match this choice.")
            return self.show(request, zone_value, body)

        label = "All zones" if node is None else (node.public_name or node.name)

        if step == "send":
            if broadcast.recently_sent(body):
                messages.error(request, "That exact message was already sent in the last 2 minutes.")
                return self.show(request, zone_value, body)
            AuditLog.objects.create(
                user=request.user,
                username=request.user.get_username(),
                action="Sent SMS broadcast",
                target=f"{count} residents, {label}"[:200],
            )
            broadcast.dispatch(resident_ids, body)
            messages.success(request, f"Sending to {count} resident{'s' if count != 1 else ''}. Progress is in the SMS log.")
            return redirect("sms-log")

        preview = {"count": count, "zone_label": label, "body": body}
        return self.show(request, zone_value, body, preview)
