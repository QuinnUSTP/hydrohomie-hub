from django.utils import timezone

from .help_models import HelpRequest
from .models import AuditLog

KIND = HelpRequest.Kind
STATUS = HelpRequest.Status

NEXT = {
    STATUS.NEW.value: STATUS.ACKNOWLEDGED.value,
    STATUS.ACKNOWLEDGED.value: STATUS.DEPLOYED.value,
    STATUS.DEPLOYED.value: STATUS.ARRIVED.value,
    STATUS.ARRIVED.value: STATUS.RESOLVED.value,
}
STAMP = {
    STATUS.ACKNOWLEDGED.value: "acknowledged_at",
    STATUS.DEPLOYED.value: "deployed_at",
    STATUS.ARRIVED.value: "arrived_at",
    STATUS.RESOLVED.value: "resolved_at",
}
AUDIT_TEXT = {
    STATUS.ACKNOWLEDGED.value: "Acknowledged help request",
    STATUS.DEPLOYED.value: "Deployed rescuers",
    STATUS.ARRIVED.value: "Rescuers arrived",
    STATUS.RESOLVED.value: "Resolved help request",
}
BUTTON = {
    STATUS.NEW.value: ("Acknowledge", "Then call the rescue team on the radio."),
    STATUS.ACKNOWLEDGED.value: ("Deploy rescuers", "Press when the rescue team answers on the radio."),
    STATUS.DEPLOYED.value: ("Rescuers have arrived", "Press when the rescue team reports they arrived."),
    STATUS.ARRIVED.value: ("Mark resolved", "Press when the person is safe."),
}
ALARM_PRIORITY = [KIND.TRAPPED.value, KIND.MEDICAL.value, KIND.EVACUATION.value, KIND.OTHER.value]


def advance(pk, user, expected):
    """Move a request one step, only if it is still at the step the staff member saw."""
    nxt = NEXT.get(expected)
    if not nxt:
        return None
    changed = HelpRequest.objects.filter(pk=pk, status=expected).update(
        status=nxt, handled_by=user, **{STAMP[nxt]: timezone.now()})
    if not changed:
        return None
    request = HelpRequest.objects.get(pk=pk)
    AuditLog.objects.create(
        user=user, username=user.get_username(), action=AUDIT_TEXT[nxt],
        target=f"#{pk} {request.get_kind_display()}"[:200])
    return nxt


def new_count():
    return HelpRequest.objects.filter(status=STATUS.NEW).count()


def build_context():
    active = list(HelpRequest.objects.exclude(status=STATUS.RESOLVED).order_by("created_at"))
    for item in active:
        label, hint = BUTTON.get(item.status, ("", ""))
        item.action_label, item.action_hint = label, hint
    recent = list(HelpRequest.objects.filter(status=STATUS.RESOLVED).order_by("-resolved_at")[:10])
    return {"active": active, "recent": recent}


def signature(active):
    return "|".join(f"{item.pk}:{item.status}" for item in active)


def alarm_kind(active):
    waiting = {item.kind for item in active if item.status == STATUS.NEW}
    for kind in ALARM_PRIORITY:
        if kind in waiting:
            return kind
    return ""
