"""Hold a flood alert SMS for staff to confirm, with a safety timer.

A threshold with "require approval" does not text residents at once. The alert
waits in the queue. Staff can edit and send it, or dismiss it. If nobody answers
within the threshold's wait time, the alert is sent automatically.
"""
import logging
import re
import threading
from datetime import timedelta

from django.conf import settings
from django.db import connection
from django.utils import timezone

from .models import Alert, AlertThreshold
from .sms import alert_recipients, build_alert_message, in_cooldown, send_sms

logger = logging.getLogger(__name__)

MAX_MESSAGE_LENGTH = 160


def clean_message(text):
    """Return the message ready to send, or raise ValueError with a reason."""
    body = re.sub(r"\s+", " ", text or "").strip()
    if not body:
        raise ValueError("Write a message first.")
    if len(body) > MAX_MESSAGE_LENGTH:
        raise ValueError(f"The message is {len(body)} characters. The limit is {MAX_MESSAGE_LENGTH}.")
    if any(ord(ch) < 32 or ord(ch) > 126 for ch in body):
        raise ValueError("Use plain letters, numbers and punctuation only.")
    lowered = body.lower()
    if "http" in lowered or "www." in lowered:
        raise ValueError("Do not put web links in an SMS.")
    return body


def hold_for_approval(alert):
    """Put a new alert in the queue. Returns True if it is now waiting for staff.

    Returns False when the alert should go the normal way: no approval needed,
    nobody to text, or the cooldown would have skipped it anyway.
    """
    threshold = AlertThreshold.objects.filter(node=alert.node, is_active=True).first()
    if threshold is None or not threshold.require_approval:
        return False
    if not alert_recipients(alert).exists():
        return False
    if in_cooldown(alert):
        return False
    alert.sms_state = Alert.SmsState.PENDING
    alert.sms_message = build_alert_message(alert)
    alert.auto_send_at = timezone.now() + timedelta(minutes=threshold.approval_wait_minutes)
    alert.save(update_fields=["sms_state", "sms_message", "auto_send_at"])
    return True


def _claim(alert_id, state, user=None):
    """Move a PENDING alert to a new state. True only for the one caller that wins."""
    reviewer = user if getattr(user, "pk", None) else None
    changed = Alert.objects.filter(pk=alert_id, sms_state=Alert.SmsState.PENDING).update(
        sms_state=state, reviewed_by=reviewer, reviewed_at=timezone.now()
    )
    return changed == 1


def send_alert_message(alert, body):
    """Text the alert's residents. Staff approval skips the cooldown."""
    return [
        send_sms(resident.phone_number, body, resident=resident, alert=alert)
        for resident in alert_recipients(alert)
    ]


def _send_now(alert_id, body):
    alert = Alert.objects.select_related("node").get(pk=alert_id)
    send_alert_message(alert, body)


def _send_later(alert_id, body):
    if not settings.SMS_ASYNC:
        _send_now(alert_id, body)
        return

    def run():
        try:
            _send_now(alert_id, body)
        except Exception:
            logger.exception("Approved alert SMS job failed for alert %s", alert_id)
        finally:
            connection.close()

    threading.Thread(target=run, name="alert-approval-sms", daemon=True).start()


def approve(alert_id, user, message):
    """Send a waiting alert with the (possibly edited) message.

    Returns False if someone else already handled it. Raises ValueError for a bad message.
    """
    body = clean_message(message)
    if not _claim(alert_id, Alert.SmsState.APPROVED, user):
        return False
    Alert.objects.filter(pk=alert_id).update(sms_message=body)
    _send_later(alert_id, body)
    return True


def dismiss(alert_id, user):
    """Do not send this alert. Returns False if someone else already handled it."""
    return _claim(alert_id, Alert.SmsState.DISMISSED, user)


def process_due_alerts(now=None):
    """Send every waiting alert whose safety timer has run out. Returns how many were sent.

    If the water already went down while the alert waited, it is dismissed instead.
    """
    now = now or timezone.now()
    due = list(
        Alert.objects.filter(sms_state=Alert.SmsState.PENDING, auto_send_at__lte=now)
        .select_related("node")
    )
    sent = 0
    for alert in due:
        if alert.status == Alert.Status.RESOLVED:
            _claim(alert.pk, Alert.SmsState.DISMISSED)
            continue
        if _claim(alert.pk, Alert.SmsState.TIMED_OUT):
            _send_later(alert.pk, alert.sms_message or build_alert_message(alert))
            sent += 1
    return sent


def pending_count():
    return Alert.objects.filter(sms_state=Alert.SmsState.PENDING).count()
