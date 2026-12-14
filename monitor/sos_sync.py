'''Carry app SOS requests between the public site and the Rescue page.

Every few seconds the hub asks the public site for active requests, adds new ones to the Rescue
page (which sounds the alarm), and tells the public site how far staff have got, so the
resident's phone shows it. It uses the same laptop token as publishing (PUBLIC_SITE_TOKEN).
'''
import json
import logging
import urllib.error
import urllib.request
from urllib.parse import urlparse

from django.conf import settings
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from . import audit
from .help_models import HelpRequest
from .publisher import PublishError, config_problem

logger = logging.getLogger(__name__)

Status = HelpRequest.Status
Kind = HelpRequest.Kind
PREFIX = 'app-'
REMOTE_ACTIVE = ('sent', 'received', 'dispatched', 'arrived')
REMOTE_RANK = {'sent': 0, 'received': 1, 'dispatched': 2, 'arrived': 3}
LOCAL_TO_REMOTE = {
    Status.NEW.value: 'received', Status.ACKNOWLEDGED.value: 'received',
    Status.DEPLOYED.value: 'dispatched', Status.ARRIVED.value: 'arrived',
    Status.RESOLVED.value: 'resolved',
}
REMOTE_TO_LOCAL = {
    'sent': Status.NEW.value, 'received': Status.NEW.value,
    'dispatched': Status.DEPLOYED.value, 'arrived': Status.ARRIVED.value,
}


def _request(method, url, token, payload=None, timeout=10):
    parsed = urlparse(url)
    if parsed.scheme not in ('https', 'http') or not parsed.hostname:
        raise PublishError('Public site address must start with https://')
    data = json.dumps(payload).encode('utf-8') if payload is not None else None
    headers = {'Authorization': 'Bearer ' + token, 'User-Agent': 'HydroHomie-Hub/1'}
    if data is not None:
        headers['Content-Type'] = 'application/json'
    request = urllib.request.Request(url, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:  # nosec B310 - scheme checked above
            body = json.loads(response.read(1000000) or b'{}')
    except urllib.error.HTTPError as exc:
        raise PublishError(f'HTTP {exc.code} from the public site (SOS sync)') from None
    except (urllib.error.URLError, OSError, ValueError) as exc:
        raise PublishError(f'Cannot reach the public site: {exc}') from None
    if not isinstance(body, dict):
        raise PublishError('The public site sent an answer the hub does not understand.')
    return body


def list_requests(base, token):
    rows = _request('GET', base + '/api/device/v1/sos/', token).get('requests')
    if not isinstance(rows, list):
        raise PublishError('The public site sent an answer the hub does not understand.')
    return rows


def push_status(base, token, remote_id, status):
    _request('POST', f'{base}/api/device/v1/sos/{int(remote_id)}/status/', token, {'status': status})


def _kind(text):
    text = str(text or '').lower()
    if 'trap' in text:
        return Kind.TRAPPED.value
    if 'medic' in text:
        return Kind.MEDICAL.value
    if 'evac' in text:
        return Kind.EVACUATION.value
    return Kind.OTHER.value


def _float(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


def _create(item, public_id):
    resident = item.get('resident') if isinstance(item.get('resident'), dict) else {}
    lines = []
    note = str(item.get('note') or '').strip()
    if note:
        lines.append(note)
    if resident.get('address'):
        lines.append('Address: ' + str(resident['address']))
    if resident.get('emergencyContact'):
        lines.append('Emergency contact: ' + str(resident['emergencyContact']))
    status = REMOTE_TO_LOCAL[item['status']]
    now = timezone.now()
    row = HelpRequest(
        public_id=public_id, kind=_kind(item.get('kind')), status=status,
        resident_name=str(resident.get('name') or 'App resident')[:150],
        phone_number=str(resident.get('phone') or '')[:20], message='\n'.join(lines),
        latitude=_float(item.get('lat')), longitude=_float(item.get('lng')),
        accuracy_m=_float(item.get('accuracy')),
        location_source=str(item.get('locationSource') or 'app')[:20],
        created_at=parse_datetime(str(item.get('createdAt') or '')) or now)
    if status in (Status.DEPLOYED.value, Status.ARRIVED.value):
        row.deployed_at = now
    if status == Status.ARRIVED.value:
        row.arrived_at = now
    row.save()
    return row


def _refresh_location(local, item):
    lat, lng = _float(item.get('lat')), _float(item.get('lng'))
    if lat is None or lng is None or (lat, lng) == (local.latitude, local.longitude):
        return
    HelpRequest.objects.filter(pk=local.pk).update(
        latitude=lat, longitude=lng, accuracy_m=_float(item.get('accuracy')))


def _handle(item, base, token, push, summary):
    remote_id = int(item['id'])
    remote = item['status']
    public_id = PREFIX + str(remote_id)
    local = HelpRequest.objects.filter(public_id=public_id).first()
    if local is None:
        if remote not in REMOTE_ACTIVE:
            return
        local = _create(item, public_id)
        summary['new'] += 1
        audit.record(None, 'Received app SOS request', f'#{local.pk} {local.get_kind_display()}')
    elif remote in ('cancelled', 'resolved'):
        closed = (HelpRequest.objects.filter(pk=local.pk).exclude(status=Status.RESOLVED)
                  .update(status=Status.RESOLVED, resolved_at=timezone.now()))
        if closed:
            audit.record(None, 'Resident closed SOS request', f'#{local.pk} {local.get_kind_display()}')
        return
    elif local.status != Status.RESOLVED:
        _refresh_location(local, item)
    want = LOCAL_TO_REMOTE[local.status]
    if want == 'resolved':
        if remote not in REMOTE_ACTIVE:
            return
    elif REMOTE_RANK.get(remote, 99) >= REMOTE_RANK[want]:
        return
    push(base, token, remote_id, want)
    summary['pushed'] += 1


def sync_once(fetch=list_requests, push=push_status):
    '''One round trip. Never raises: a problem is reported in the returned summary.'''
    summary = {'ok': True, 'new': 0, 'pushed': 0, 'error': ''}
    problem = config_problem()
    if problem:
        summary.update(ok=False, error=problem)
        return summary
    base = settings.PUBLIC_SITE_URL.rstrip('/')
    token = settings.PUBLIC_SITE_TOKEN
    try:
        for item in fetch(base, token):
            try:
                _handle(item, base, token, push, summary)
            except PublishError:
                raise
            except (KeyError, ValueError, TypeError, AttributeError):
                logger.exception('Skipped a malformed SOS request from the public site')
    except PublishError as exc:
        summary.update(ok=False, error=str(exc)[:300])
    return summary
