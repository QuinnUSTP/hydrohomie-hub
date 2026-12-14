"""Text a free-form message to opted-in residents, with the same safeguards as alerts."""
import logging
import threading
from datetime import timedelta

from django.conf import settings
from django.db import connection
from django.db.models import Q
from django.utils import timezone

from .models import Resident, SMSLog
from .sms import send_sms

logger = logging.getLogger(__name__)

# The same text sent again inside this window is refused (stops a double click).
DUPLICATE_WINDOW = timedelta(minutes=2)


def recipients(node=None):
    """Opted-in residents. With a zone: that zone plus residents who have no zone."""
    queryset = Resident.objects.filter(receives_sms=True)
    if node is not None:
        queryset = queryset.filter(Q(node=node) | Q(node__isnull=True))
    return queryset


def recently_sent(body):
    since = timezone.now() - DUPLICATE_WINDOW
    return SMSLog.objects.filter(
        direction=SMSLog.Direction.OUTBOUND,
        alert__isnull=True,
        body=body,
        created_at__gte=since,
    ).exists()


def _send_all(resident_ids, body):
    for resident in Resident.objects.filter(pk__in=resident_ids):
        send_sms(resident.phone_number, body, resident=resident)


def dispatch(resident_ids, body):
    """Send without blocking the page when SMS_ASYNC is on."""
    if not settings.SMS_ASYNC:
        _send_all(resident_ids, body)
        return

    def run():
        try:
            _send_all(resident_ids, body)
        except Exception:
            logger.exception("Broadcast SMS job failed")
        finally:
            connection.close()

    threading.Thread(target=run, name="broadcast-sms", daemon=True).start()
