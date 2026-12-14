from django.test import TestCase, override_settings

from .help_models import HelpRequest
from .models import AuditLog
from .publisher import PublishError
from .sos_sync import sync_once

S = HelpRequest.Status


def item(id=7, status='sent', **extra):
    data = {
        'id': id, 'status': status, 'kind': 'Trapped', 'note': 'Water in the house',
        'lat': 8.5, 'lng': 124.6, 'accuracy': 10.0, 'locationSource': 'gps',
        'createdAt': '2026-12-15T04:00:00Z', 'updatedAt': '2026-12-15T04:00:00Z',
        'resident': {'name': 'Ana Cruz', 'phone': '+639170000001',
                     'emergencyContact': '+639170000002', 'address': 'NHA, Kauswagan'},
    }
    data.update(extra)
    return data


@override_settings(PUBLIC_PUBLISH_ENABLED=True, PUBLIC_SITE_URL='https://example.test',
                   PUBLIC_SITE_TOKEN='hh_abc_secret')
class SosSyncTests(TestCase):
    def setUp(self):
        self.pushed = []

    def push(self, base, token, remote_id, status):
        self.pushed.append((remote_id, status))

    def run_sync(self, *items):
        return sync_once(fetch=lambda base, token: list(items), push=self.push)

    def local(self):
        return HelpRequest.objects.get(public_id='app-7')

    def test_new_request_lands_on_the_rescue_page_and_is_confirmed(self):
        summary = self.run_sync(item())
        self.assertEqual((summary['ok'], summary['new'], summary['pushed']), (True, 1, 1))
        row = self.local()
        self.assertEqual((row.status, row.kind, row.resident_name, row.phone_number),
                         (S.NEW, 'TRAPPED', 'Ana Cruz', '+639170000001'))
        self.assertEqual((row.latitude, row.longitude, row.accuracy_m), (8.5, 124.6, 10.0))
        self.assertIn('Water in the house', row.message)
        self.assertIn('NHA, Kauswagan', row.message)
        self.assertIn('+639170000002', row.message)
        self.assertFalse(row.is_test)
        self.assertEqual(self.pushed, [(7, 'received')])
        self.assertTrue(AuditLog.objects.filter(action='Received app SOS request').exists())

    def test_same_request_is_not_added_or_confirmed_twice(self):
        self.run_sync(item())
        self.pushed.clear()
        summary = self.run_sync(item(status='received'))
        self.assertEqual((summary['new'], summary['pushed']), (0, 0))
        self.assertEqual(HelpRequest.objects.count(), 1)
        self.assertEqual(self.pushed, [])

    def test_each_staff_step_is_sent_back(self):
        self.run_sync(item())
        self.pushed.clear()
        steps = [(S.ACKNOWLEDGED, 'received', None), (S.DEPLOYED, 'dispatched', 'dispatched'),
                 (S.ARRIVED, 'arrived', 'arrived'), (S.RESOLVED, 'resolved', 'resolved')]
        remote = 'received'
        for local_status, remote_status, expected in steps:
            HelpRequest.objects.filter(public_id='app-7').update(status=local_status)
            self.run_sync(item(status=remote))
            if expected:
                self.assertEqual(self.pushed[-1], (7, expected))
                remote = expected
        self.assertEqual([s for _, s in self.pushed], ['dispatched', 'arrived', 'resolved'])

    def test_a_missed_update_is_retried_on_the_next_round(self):
        self.run_sync(item())
        HelpRequest.objects.filter(public_id='app-7').update(status=S.DEPLOYED)
        self.pushed.clear()
        self.run_sync(item(status='received'))
        self.run_sync(item(status='received'))
        self.assertEqual(self.pushed, [(7, 'dispatched'), (7, 'dispatched')])

    def test_resident_cancelling_closes_it_on_the_hub(self):
        self.run_sync(item())
        self.pushed.clear()
        self.run_sync(item(status='cancelled'))
        row = self.local()
        self.assertEqual(row.status, S.RESOLVED)
        self.assertIsNotNone(row.resolved_at)
        self.assertEqual(self.pushed, [])
        self.assertTrue(AuditLog.objects.filter(action='Resident closed SOS request').exists())

    def test_closed_request_never_seen_before_is_ignored(self):
        self.run_sync(item(status='cancelled'), item(id=8, status='resolved'))
        self.assertEqual(HelpRequest.objects.count(), 0)

    def test_request_already_under_way_keeps_its_stage(self):
        self.run_sync(item(status='dispatched'))
        self.assertEqual(self.local().status, S.DEPLOYED)
        self.assertEqual(self.pushed, [])

    def test_moving_resident_updates_the_location(self):
        self.run_sync(item())
        self.run_sync(item(status='received', lat=8.51, lng=124.61, accuracy=5.0))
        row = self.local()
        self.assertEqual((row.latitude, row.longitude, row.accuracy_m), (8.51, 124.61, 5.0))

    def test_kinds_are_mapped(self):
        for number, (text, kind) in enumerate([('Need evacuation', 'EVACUATION'), ('Medical help', 'MEDICAL'),
                                               ('Something else', 'OTHER')], start=20):
            self.run_sync(item(id=number, kind=text))
            self.assertEqual(HelpRequest.objects.get(public_id=f'app-{number}').kind, kind)

    def test_unreachable_public_site_is_reported_not_raised(self):
        def broken(base, token):
            raise PublishError('Cannot reach the public site: timed out')
        summary = sync_once(fetch=broken, push=self.push)
        self.assertFalse(summary['ok'])
        self.assertIn('timed out', summary['error'])

    def test_one_bad_item_does_not_block_the_rest(self):
        summary = self.run_sync({'id': 'x'}, {'status': 'sent'}, item())
        self.assertTrue(summary['ok'])
        self.assertEqual(HelpRequest.objects.count(), 1)

    @override_settings(PUBLIC_PUBLISH_ENABLED=False)
    def test_switched_off_publishing_means_no_sync(self):
        summary = self.run_sync(item())
        self.assertFalse(summary['ok'])
        self.assertEqual(HelpRequest.objects.count(), 0)
