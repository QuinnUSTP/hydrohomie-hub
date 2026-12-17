'''Copy residents who signed up in the phone app from the public site to the Residents page.

App sign-ups are not phone-verified, so a new one arrives with SMS alerts off and no zone. Staff
turn SMS on and pick the zone after checking the person. Staff edits are never overwritten, and a
resident removed on the public site is left alone here. Uses the laptop token (PUBLIC_SITE_TOKEN).
'''
import logging
import re

from django.conf import settings
from django.db import IntegrityError, transaction

from . import audit
from .models import Resident
from .publisher import PublishError, config_problem
from .sos_sync import _request

logger = logging.getLogger(__name__)


def list_residents(base, token):
    rows = _request('GET', base + '/api/device/v1/residents/', token).get('residents')
    if not isinstance(rows, list):
        raise PublishError('The public site sent an answer the hub does not understand.')
    return rows


def hub_phone(value):
    '''09171234567, 639171234567 or +639171234567 -> +639171234567. None if it is not a PH mobile.'''
    digits = re.sub(r'\D', '', str(value or ''))
    if digits.startswith('0') and len(digits) == 11:
        digits = '63' + digits[1:]
    if digits.startswith('639') and len(digits) == 12:
        return '+' + digits
    return None


def _handle(item, summary):
    username = str(item.get('username') or '').strip()[:30]
    phone = hub_phone(item.get('phone'))
    if not username or not phone:
        summary['skipped'] += 1
        return
    if Resident.objects.filter(app_username=username).exists():
        return
    existing = Resident.objects.filter(phone_number=phone).first()
    if existing:
        if not existing.app_username:
            # Staff already added this person by hand: link it, change nothing else.
            Resident.objects.filter(pk=existing.pk).update(app_username=username)
            summary['linked'] += 1
        return
    name = str(item.get('name') or '').strip()[:150] or username
    try:
        with transaction.atomic():
            Resident.objects.create(
                full_name=name, phone_number=phone, address=str(item.get('address') or '').strip()[:250],
                receives_sms=False, node=None, app_username=username)
    except IntegrityError:
        return
    summary['new'] += 1
    audit.record(None, 'Added app resident', f'{name} ({username})')


def sync_once(fetch=list_residents):
    '''One round trip. Never raises: a problem is reported in the returned summary.'''
    summary = {'ok': True, 'new': 0, 'linked': 0, 'skipped': 0, 'error': ''}
    problem = config_problem()
    if problem:
        summary.update(ok=False, error=problem)
        return summary
    try:
        for item in fetch(settings.PUBLIC_SITE_URL.rstrip('/'), settings.PUBLIC_SITE_TOKEN):
            if isinstance(item, dict):
                _handle(item, summary)
    except PublishError as exc:
        summary.update(ok=False, error=str(exc).replace('(SOS sync)', '(resident sync)')[:300])
    return summary
