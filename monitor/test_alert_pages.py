from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings

from .forms import ThresholdForm
from .models import Alert, AlertThreshold, Resident, SensorNode
from .roles import OPERATOR, VIEWER, set_role
from .services import save_reading

SMS_ON = dict(
    SMS_ENABLED=True,
    SMS_ASYNC=False,
    IPROG_API_TOKEN="token",
    IPROG_SMS_PROVIDER=None,
    GSM_BACKUP_ENABLED=False,
)

OK = {"status": 200, "message": "queued", "message_id": "iSms-test1"}


def api():
    return patch("monitor.sms._post", return_value=dict(OK))


@override_settings(**SMS_ON)
class AlertPageTests(TestCase):
    def setUp(self):
        self.z1 = SensorNode.objects.create(node_id="Z1", name="Zone 1", location="Purok 1")
        AlertThreshold.objects.create(node=self.z1, alert_distance_cm=30, require_approval=True)
        Resident.objects.create(full_name="A", phone_number="+639170000001", node=self.z1)
        users = get_user_model().objects
        self.operator = users.create_user("op", password="x")
        set_role(self.operator, OPERATOR)
        self.viewer = users.create_user("view", password="x")
        set_role(self.viewer, VIEWER)
        with api():
            save_reading(self.z1, 20.0, True)
        self.alert = Alert.objects.get()

    def test_operator_sees_the_waiting_alert(self):
        self.client.force_login(self.operator)
        response = self.client.get("/dashboard/alerts/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Zone 1")
        self.assertContains(response, "1 resident will be texted")
        self.assertContains(response, "HydroHomie flood alert")

    def test_banner_shows_on_other_pages(self):
        self.client.force_login(self.operator)
        response = self.client.get("/dashboard/")
        self.assertContains(response, "waiting for staff")

    def test_viewer_is_refused_and_anonymous_is_sent_to_login(self):
        self.client.force_login(self.viewer)
        self.assertEqual(self.client.get("/dashboard/alerts/").status_code, 403)
        self.client.logout()
        self.assertEqual(self.client.get("/dashboard/alerts/").status_code, 302)

    def test_send_uses_the_edited_message(self):
        self.client.force_login(self.operator)
        with api() as post:
            response = self.client.post(
                f"/dashboard/alerts/{self.alert.pk}/send/", {"message": "Go to the gym now."}
            )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(post.call_args.args[0]["message"], "Go to the gym now.")
        self.alert.refresh_from_db()
        self.assertEqual(self.alert.sms_state, Alert.SmsState.APPROVED)
        self.assertEqual(self.alert.reviewed_by, self.operator)

    def test_bad_message_is_refused_and_the_alert_keeps_waiting(self):
        self.client.force_login(self.operator)
        with api() as post:
            self.client.post(f"/dashboard/alerts/{self.alert.pk}/send/", {"message": "See http://x.example"})
        post.assert_not_called()
        self.alert.refresh_from_db()
        self.assertEqual(self.alert.sms_state, Alert.SmsState.PENDING)

    def test_dismiss_sends_nothing(self):
        self.client.force_login(self.operator)
        with api() as post:
            self.client.post(f"/dashboard/alerts/{self.alert.pk}/dismiss/")
        post.assert_not_called()
        self.alert.refresh_from_db()
        self.assertEqual(self.alert.sms_state, Alert.SmsState.DISMISSED)

    def test_send_page_does_not_answer_get(self):
        self.client.force_login(self.operator)
        self.assertEqual(self.client.get(f"/dashboard/alerts/{self.alert.pk}/send/").status_code, 405)

    def test_viewer_cannot_send(self):
        self.client.force_login(self.viewer)
        with api() as post:
            response = self.client.post(f"/dashboard/alerts/{self.alert.pk}/send/", {"message": "Hello"})
        self.assertEqual(response.status_code, 403)
        post.assert_not_called()


class ThresholdFormDefaultTests(TestCase):
    def test_new_threshold_asks_staff_first(self):
        self.assertTrue(ThresholdForm()["require_approval"].value())

    def test_existing_threshold_keeps_its_setting(self):
        node = SensorNode.objects.create(node_id="Z9", name="Zone 9")
        threshold = AlertThreshold.objects.create(node=node, alert_distance_cm=30)
        self.assertFalse(ThresholdForm(instance=threshold)["require_approval"].value())

    def test_wait_minutes_is_optional_and_defaults_to_five(self):
        node = SensorNode.objects.create(node_id="Z8", name="Zone 8")
        form = ThresholdForm(data={"node": node.pk, "alert_distance_cm": 25,
                                   "cooldown_minutes": 15, "is_active": "on"})
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data["approval_wait_minutes"], 5)

    def test_wait_minutes_must_be_at_least_one(self):
        node = SensorNode.objects.create(node_id="Z7", name="Zone 7")
        form = ThresholdForm(data={"node": node.pk, "alert_distance_cm": 25,
                                   "cooldown_minutes": 15, "approval_wait_minutes": 0})
        self.assertFalse(form.is_valid())
        self.assertIn("approval_wait_minutes", form.errors)
