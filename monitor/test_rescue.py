from django.contrib.auth import get_user_model
from django.test import TestCase

from .help_models import HelpRequest
from .models import AuditLog
from .roles import OPERATOR, VIEWER, set_role

S = HelpRequest.Status
RESCUE_ACTIONS = [
    "Acknowledged help request", "Deployed rescuers",
    "Rescuers arrived", "Resolved help request",
]


class RescueTests(TestCase):
    def setUp(self):
        users = get_user_model().objects
        self.operator = users.create_user("op", password="x")
        set_role(self.operator, OPERATOR)
        self.viewer = users.create_user("view", password="x")
        set_role(self.viewer, VIEWER)
        self.req = HelpRequest.objects.create(
            public_id="p1", kind="TRAPPED", resident_name="Ana Cruz",
            phone_number="+639170000001", latitude=8.5, longitude=124.6, accuracy_m=12)

    def advance(self, current):
        return self.client.post(f"/dashboard/rescue/{self.req.pk}/advance/", {"current": current})

    def test_operator_sees_the_request_and_the_button(self):
        self.client.force_login(self.operator)
        response = self.client.get("/dashboard/rescue/")
        self.assertContains(response, "Ana Cruz")
        self.assertContains(response, "Trapped")
        self.assertContains(response, "Acknowledge")
        self.assertContains(response, "Open in maps")
        self.assertContains(response, "8.500000, 124.600000")

    def test_viewer_sees_the_request_but_has_no_buttons(self):
        self.client.force_login(self.viewer)
        response = self.client.get("/dashboard/rescue/")
        self.assertContains(response, "Ana Cruz")
        self.assertNotContains(response, "Acknowledge")

    def test_anonymous_is_sent_to_login(self):
        self.assertEqual(self.client.get("/dashboard/rescue/").status_code, 302)
        self.assertEqual(self.client.get("/dashboard/rescue/state/").status_code, 302)

    def test_request_without_location_says_so(self):
        HelpRequest.objects.filter(pk=self.req.pk).update(latitude=None, longitude=None)
        self.client.force_login(self.operator)
        self.assertContains(self.client.get("/dashboard/rescue/"), "No location was sent.")

    def test_full_flow_is_stamped_and_audited(self):
        self.client.force_login(self.operator)
        for current in (S.NEW, S.ACKNOWLEDGED, S.DEPLOYED, S.ARRIVED):
            self.advance(current.value)
        self.req.refresh_from_db()
        self.assertEqual(self.req.status, S.RESOLVED)
        for field in ("acknowledged_at", "deployed_at", "arrived_at", "resolved_at"):
            self.assertIsNotNone(getattr(self.req, field), field)
        self.assertEqual(self.req.handled_by, self.operator)
        logged = list(AuditLog.objects.filter(username="op", action__in=RESCUE_ACTIONS)
                      .order_by("id").values_list("action", flat=True))
        self.assertEqual(logged, RESCUE_ACTIONS)

    def test_a_stale_or_double_click_does_not_skip_a_step(self):
        self.client.force_login(self.operator)
        self.advance("NEW")
        self.advance("NEW")
        self.advance("ARRIVED")
        self.req.refresh_from_db()
        self.assertEqual(self.req.status, S.ACKNOWLEDGED)
        self.assertEqual(AuditLog.objects.filter(action__in=RESCUE_ACTIONS).count(), 1)

    def test_viewer_cannot_advance(self):
        self.client.force_login(self.viewer)
        self.assertEqual(self.advance("NEW").status_code, 403)
        self.req.refresh_from_db()
        self.assertEqual(self.req.status, S.NEW)

    def test_state_picks_the_most_urgent_alarm_and_signature_changes(self):
        HelpRequest.objects.create(public_id="p2", kind="MEDICAL")
        self.client.force_login(self.operator)
        first = self.client.get("/dashboard/rescue/state/").json()
        self.assertEqual(first["alarm_kind"], "TRAPPED")
        self.assertIn("Ana Cruz", first["html"])
        self.advance("NEW")
        second = self.client.get("/dashboard/rescue/state/").json()
        self.assertEqual(second["alarm_kind"], "MEDICAL")
        self.assertNotEqual(first["signature"], second["signature"])

    def test_no_alarm_once_everything_is_acknowledged(self):
        self.client.force_login(self.operator)
        self.advance("NEW")
        self.assertEqual(self.client.get("/dashboard/rescue/state/").json()["alarm_kind"], "")

    def test_test_request_is_marked_as_a_test(self):
        self.client.force_login(self.operator)
        self.client.post("/dashboard/rescue/test/", {"kind": "MEDICAL"})
        test = HelpRequest.objects.get(is_test=True)
        self.assertEqual((test.kind, test.status), ("MEDICAL", S.NEW))
        self.assertTrue(AuditLog.objects.filter(action="Sent test help request").exists())

    def test_banner_shows_on_other_pages_for_operators_only(self):
        self.client.force_login(self.operator)
        self.assertContains(self.client.get("/dashboard/"), "waiting for a response")
        self.client.force_login(self.viewer)
        self.assertNotContains(self.client.get("/dashboard/"), "waiting for a response")
