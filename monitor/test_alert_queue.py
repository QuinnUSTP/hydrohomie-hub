from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.utils import timezone

from . import alert_approval
from .models import Alert, AlertThreshold, Resident, SensorNode, SMSLog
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
class AlertQueueTests(TestCase):
    def setUp(self):
        self.z1 = SensorNode.objects.create(node_id="Z1", name="Zone 1", location="Purok 1")
        self.threshold = AlertThreshold.objects.create(
            node=self.z1, alert_distance_cm=30, cooldown_minutes=30,
            require_approval=True, approval_wait_minutes=5,
        )
        Resident.objects.create(full_name="A", phone_number="+639170000001", node=self.z1)
        Resident.objects.create(full_name="D", phone_number="+639170000004")
        self.user = get_user_model().objects.create_user("op", password="x")

    def raise_alert(self):
        with api() as post:
            save_reading(self.z1, 20.0, True)
        return Alert.objects.get(), post

    def test_alert_waits_for_staff_and_sends_nothing(self):
        alert, post = self.raise_alert()
        post.assert_not_called()
        self.assertEqual(alert.sms_state, Alert.SmsState.PENDING)
        self.assertIn("Purok 1", alert.sms_message)
        wait = alert.auto_send_at - timezone.now()
        self.assertTrue(timedelta(minutes=4) < wait <= timedelta(minutes=5))
        self.assertEqual(SMSLog.objects.count(), 0)

    def test_threshold_without_approval_still_sends_at_once(self):
        AlertThreshold.objects.update(require_approval=False)
        alert, post = self.raise_alert()
        self.assertEqual(post.call_count, 2)
        self.assertEqual(alert.sms_state, Alert.SmsState.AUTO)

    def test_approve_sends_the_edited_message_to_the_right_residents(self):
        alert, _ = self.raise_alert()
        with api() as post:
            self.assertTrue(alert_approval.approve(alert.pk, self.user, "Water is rising. Go to the gym."))
        sent = sorted(c.args[0]["phone_number"] for c in post.call_args_list)
        self.assertEqual(sent, ["639170000001", "639170000004"])
        self.assertEqual(post.call_args.args[0]["message"], "Water is rising. Go to the gym.")
        alert.refresh_from_db()
        self.assertEqual(alert.sms_state, Alert.SmsState.APPROVED)
        self.assertEqual(alert.reviewed_by, self.user)
        self.assertIsNotNone(alert.reviewed_at)

    def test_second_approval_does_not_send_again(self):
        alert, _ = self.raise_alert()
        with api() as post:
            self.assertTrue(alert_approval.approve(alert.pk, self.user, "First"))
            self.assertFalse(alert_approval.approve(alert.pk, self.user, "Second"))
        self.assertEqual(post.call_count, 2)

    def test_dismiss_sends_nothing(self):
        alert, _ = self.raise_alert()
        with api() as post:
            self.assertTrue(alert_approval.dismiss(alert.pk, self.user))
            self.assertFalse(alert_approval.approve(alert.pk, self.user, "Too late"))
        post.assert_not_called()
        alert.refresh_from_db()
        self.assertEqual(alert.sms_state, Alert.SmsState.DISMISSED)

    def test_safety_timer_sends_once_when_nobody_answers(self):
        alert, _ = self.raise_alert()
        Alert.objects.update(auto_send_at=timezone.now() - timedelta(seconds=1))
        with api() as post:
            self.assertEqual(alert_approval.process_due_alerts(), 1)
            self.assertEqual(alert_approval.process_due_alerts(), 0)
        self.assertEqual(post.call_count, 2)
        alert.refresh_from_db()
        self.assertEqual(alert.sms_state, Alert.SmsState.TIMED_OUT)

    def test_timer_does_not_fire_early(self):
        self.raise_alert()
        with api() as post:
            self.assertEqual(alert_approval.process_due_alerts(), 0)
        post.assert_not_called()

    def test_any_new_reading_runs_the_timer(self):
        self.raise_alert()
        Alert.objects.update(auto_send_at=timezone.now() - timedelta(seconds=1))
        with api() as post:
            save_reading(self.z1, 18.0, True)
        self.assertEqual(post.call_count, 2)

    def test_water_that_went_down_is_dismissed_not_sent(self):
        alert, _ = self.raise_alert()
        with api() as post:
            save_reading(self.z1, 80.0, False)
            Alert.objects.update(auto_send_at=timezone.now() - timedelta(seconds=1))
            self.assertEqual(alert_approval.process_due_alerts(), 0)
        post.assert_not_called()
        alert.refresh_from_db()
        self.assertEqual(alert.sms_state, Alert.SmsState.DISMISSED)

    def test_cooldown_skips_the_queue_like_before(self):
        with api():
            self.raise_alert()
            alert = Alert.objects.get()
            alert_approval.approve(alert.pk, self.user, "Sent")
            save_reading(self.z1, 80.0, False)
            save_reading(self.z1, 20.0, True)
        newest = Alert.objects.order_by("-pk").first()
        self.assertEqual(newest.sms_state, Alert.SmsState.AUTO)

    def test_no_residents_means_nothing_to_approve(self):
        Resident.objects.all().delete()
        alert, post = self.raise_alert()
        post.assert_not_called()
        self.assertEqual(alert.sms_state, Alert.SmsState.AUTO)


class CleanMessageTests(TestCase):
    def test_plain_text_is_accepted_and_spaces_are_tidied(self):
        self.assertEqual(alert_approval.clean_message("  Go   to the gym. "), "Go to the gym.")

    def test_bad_messages_are_refused(self):
        for bad in ("", "   ", "x" * 161, "See http://x.example", "Visit www.x.example", "Mag-ingat po \u2014 baha"):
            with self.assertRaises(ValueError, msg=bad):
                alert_approval.clean_message(bad)
