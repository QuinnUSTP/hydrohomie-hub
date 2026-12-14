from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings

from .models import Announcement, AuditLog, Resident, SensorNode, SMSLog
from .roles import OPERATOR, VIEWER, set_role

SMS_ON = dict(
    SMS_ENABLED=True,
    SMS_ASYNC=False,
    IPROG_API_TOKEN="token",
    IPROG_SMS_PROVIDER=None,
    GSM_BACKUP_ENABLED=False,
)

OK = {"status": 200, "message": "queued", "message_id": "iSms-test1"}
URL = "/dashboard/broadcast/"


def api():
    return patch("monitor.sms._post", return_value=dict(OK))


@override_settings(**SMS_ON)
class BroadcastTests(TestCase):
    def setUp(self):
        self.z1 = SensorNode.objects.create(node_id="Z1", name="Zone 1")
        self.z2 = SensorNode.objects.create(node_id="Z2", name="Zone 2")
        Resident.objects.create(full_name="A", phone_number="+639170000001", node=self.z1)
        Resident.objects.create(full_name="B", phone_number="+639170000002", node=self.z2)
        Resident.objects.create(full_name="C", phone_number="+639170000003")
        Resident.objects.create(
            full_name="D", phone_number="+639170000004", node=self.z1, receives_sms=False
        )
        users = get_user_model().objects
        self.operator = users.create_user("op", password="x")
        set_role(self.operator, OPERATOR)
        self.viewer = users.create_user("view", password="x")
        set_role(self.viewer, VIEWER)
        self.client.force_login(self.operator)

    def test_viewer_is_refused_and_anonymous_is_sent_to_login(self):
        self.client.force_login(self.viewer)
        self.assertEqual(self.client.get(URL).status_code, 403)
        self.client.logout()
        self.assertEqual(self.client.get(URL).status_code, 302)

    def test_form_lists_the_zones(self):
        response = self.client.get(URL)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Zone 1")
        self.assertContains(response, "Zone 2")

    def test_announcement_text_can_prefill_the_form(self):
        note = Announcement.objects.create(title="Event", body="Meeting at the\nBarangay Hall at 3 PM.")
        response = self.client.get(f"{URL}?announcement={note.pk}")
        self.assertContains(response, "Meeting at the Barangay Hall at 3 PM.")

    def test_review_shows_the_count_and_sends_nothing(self):
        with api() as post:
            response = self.client.post(URL, {"zone": "all", "message": "Meeting at 3 PM.", "step": "preview"})
        self.assertContains(response, "3 residents")
        post.assert_not_called()
        self.assertEqual(SMSLog.objects.count(), 0)

    def test_zone_review_includes_residents_without_a_zone(self):
        with api():
            response = self.client.post(
                URL, {"zone": str(self.z1.pk), "message": "Meeting at 3 PM.", "step": "preview"}
            )
        self.assertContains(response, "2 residents")

    def test_send_texts_only_residents_with_sms_on(self):
        with api() as post:
            response = self.client.post(URL, {"zone": "all", "message": "Meeting at 3 PM.", "step": "send"})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(post.call_count, 3)
        logs = SMSLog.objects.all()
        self.assertEqual(logs.count(), 3)
        self.assertFalse(logs.filter(phone_number="+639170000004").exists())
        self.assertTrue(all(log.alert is None for log in logs))
        self.assertEqual(post.call_args.args[0]["message"], "Meeting at 3 PM.")

    def test_zone_send_reaches_that_zone_and_unzoned_residents(self):
        with api() as post:
            self.client.post(URL, {"zone": str(self.z1.pk), "message": "Zone 1 meeting.", "step": "send"})
        self.assertEqual(post.call_count, 2)

    def test_web_links_are_refused(self):
        with api() as post:
            response = self.client.post(URL, {"zone": "all", "message": "See http://x.example", "step": "send"})
        self.assertContains(response, "web links")
        post.assert_not_called()

    def test_unknown_zone_is_refused(self):
        with api() as post:
            response = self.client.post(URL, {"zone": "9999", "message": "Hello.", "step": "send"})
        self.assertContains(response, "Pick a zone")
        post.assert_not_called()

    def test_same_message_twice_in_a_row_is_refused(self):
        data = {"zone": "all", "message": "Meeting at 3 PM.", "step": "send"}
        with api() as post:
            self.client.post(URL, data)
            response = self.client.post(URL, data)
        self.assertContains(response, "already sent")
        self.assertEqual(post.call_count, 3)

    @override_settings(SMS_ENABLED=False)
    def test_nothing_is_sent_when_sms_is_off(self):
        with api() as post:
            response = self.client.post(URL, {"zone": "all", "message": "Hello.", "step": "send"})
        self.assertContains(response, "SMS is turned off")
        post.assert_not_called()

    def test_send_is_recorded_in_the_audit_log(self):
        with api():
            self.client.post(URL, {"zone": "all", "message": "Meeting at 3 PM.", "step": "send"})
        entry = AuditLog.objects.get(action="Sent SMS broadcast")
        self.assertEqual(entry.username, "op")
        self.assertIn("3 residents", entry.target)

    def test_edit_goes_back_to_the_form_with_the_text(self):
        response = self.client.post(URL, {"zone": "all", "message": "Meeting at 3 PM.", "step": "edit"})
        self.assertContains(response, "Meeting at 3 PM.")
        self.assertContains(response, "Review")
