from django.test import TestCase, override_settings

from .models import Resident, SensorNode
from .publisher import PublishError
from .resident_sync import hub_phone, sync_once


def person(username='ana', phone='+639170000001', **extra):
    data = {'username': username, 'name': 'Ana Cruz', 'phone': phone, 'address': 'NHA, Kauswagan',
            'phoneVerified': False, 'createdAt': '2026-12-15T04:00:00+00:00'}
    data.update(extra)
    return data


@override_settings(PUBLIC_PUBLISH_ENABLED=True, PUBLIC_SITE_URL='https://example.test',
                   PUBLIC_SITE_TOKEN='hh_abc_secret')
class ResidentSyncTests(TestCase):
    def run_sync(self, *rows):
        return sync_once(fetch=lambda base, token: list(rows))

    def test_new_app_resident_arrives_with_sms_off_and_no_zone(self):
        summary = self.run_sync(person())
        self.assertEqual((summary['ok'], summary['new']), (True, 1))
        r = Resident.objects.get()
        self.assertEqual((r.full_name, r.phone_number, r.app_username), ('Ana Cruz', '+639170000001', 'ana'))
        self.assertFalse(r.receives_sms)
        self.assertIsNone(r.node)

    def test_running_twice_adds_nobody_new(self):
        self.run_sync(person())
        self.assertEqual(self.run_sync(person())['new'], 0)
        self.assertEqual(Resident.objects.count(), 1)

    def test_staff_edits_are_kept(self):
        self.run_sync(person())
        zone = SensorNode.objects.create(node_id='Z1', name='Zone 1')
        Resident.objects.update(full_name='Ana C.', receives_sms=True, node=zone)
        self.run_sync(person(name='Changed in app'))
        r = Resident.objects.get()
        self.assertEqual((r.full_name, r.receives_sms, r.node), ('Ana C.', True, zone))

    def test_hand_added_resident_with_same_phone_is_linked_not_duplicated(self):
        Resident.objects.create(full_name='nard', phone_number='+639170000001', receives_sms=True)
        summary = self.run_sync(person(phone='09170000001'))
        self.assertEqual((summary['new'], summary['linked']), (0, 1))
        r = Resident.objects.get()
        self.assertEqual((r.full_name, r.app_username, r.receives_sms), ('nard', 'ana', True))

    def test_bad_phone_is_skipped(self):
        summary = self.run_sync(person(phone='12345'), 'not a dict')
        self.assertEqual((summary['new'], summary['skipped']), (0, 1))
        self.assertFalse(Resident.objects.exists())

    def test_public_site_error_is_reported_not_raised(self):
        def fail(base, token):
            raise PublishError('HTTP 404 from the public site (SOS sync)')
        summary = sync_once(fetch=fail)
        self.assertFalse(summary['ok'])
        self.assertIn('404', summary['error'])
        self.assertIn('resident sync', summary['error'])

    def test_phone_formats(self):
        self.assertEqual(hub_phone('09171234567'), '+639171234567')
        self.assertEqual(hub_phone('639171234567'), '+639171234567')
        self.assertEqual(hub_phone('+63 917 123 4567'), '+639171234567')
        self.assertIsNone(hub_phone('+12025550123'))
