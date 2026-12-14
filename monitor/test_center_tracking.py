from django.contrib.auth import get_user_model
from django.test import TestCase

from .models import AuditLog, EvacuationCenter
from .place_pages import fill_level
from .roles import OPERATOR, VIEWER, set_role


class CenterTrackingTests(TestCase):
    def setUp(self):
        users = get_user_model().objects
        self.operator = users.create_user("op", password="x")
        set_role(self.operator, OPERATOR)
        self.viewer = users.create_user("view", password="x")
        set_role(self.viewer, VIEWER)
        self.gym = EvacuationCenter.objects.create(
            name="Gym", latitude=8.5, longitude=124.6, capacity=100, occupied=10)

    def test_fill_levels(self):
        self.assertEqual(fill_level(self.gym)[2:], ("bg-success", False))
        self.gym.occupied = 80
        self.assertEqual(fill_level(self.gym)[2:], ("bg-warning", False))
        self.gym.occupied = 100
        self.assertEqual(fill_level(self.gym)[2:], ("bg-danger", True))
        self.gym.occupied = 130
        percent, width, _, _ = fill_level(self.gym)
        self.assertEqual((percent, width), (130, 100))

    def test_page_shows_bar_and_full_warning(self):
        self.gym.occupied = 100
        self.gym.save()
        self.client.force_login(self.operator)
        response = self.client.get("/dashboard/centers/")
        self.assertContains(response, "progress-bar bg-danger")
        self.assertContains(response, "FULL")
        self.assertContains(response, "Mark")

    def test_buttons_change_the_count_and_never_go_below_zero(self):
        self.client.force_login(self.operator)
        url = f"/dashboard/centers/{self.gym.pk}/adjust/"
        self.client.post(url, {"action": "plus5"})
        self.gym.refresh_from_db()
        self.assertEqual(self.gym.occupied, 15)
        self.client.post(url, {"action": "minus1"})
        self.gym.refresh_from_db()
        self.assertEqual(self.gym.occupied, 14)
        for _ in range(4):
            self.client.post(url, {"action": "minus5"})
        self.gym.refresh_from_db()
        self.assertEqual(self.gym.occupied, 0)

    def test_toggle_closes_and_is_audited(self):
        self.client.force_login(self.operator)
        self.client.post(f"/dashboard/centers/{self.gym.pk}/adjust/", {"action": "toggle"})
        self.gym.refresh_from_db()
        self.assertFalse(self.gym.is_open)
        self.assertTrue(AuditLog.objects.filter(action="Closed evacuation center", target="Gym").exists())

    def test_unknown_action_changes_nothing(self):
        self.client.force_login(self.operator)
        self.client.post(f"/dashboard/centers/{self.gym.pk}/adjust/", {"action": "explode"})
        self.gym.refresh_from_db()
        self.assertEqual(self.gym.occupied, 10)
        self.assertTrue(self.gym.is_open)

    def test_viewer_is_refused_and_get_is_not_allowed(self):
        url = f"/dashboard/centers/{self.gym.pk}/adjust/"
        self.client.force_login(self.viewer)
        self.assertEqual(self.client.post(url, {"action": "plus1"}).status_code, 403)
        self.client.force_login(self.operator)
        self.assertEqual(self.client.get(url).status_code, 405)
        self.gym.refresh_from_db()
        self.assertEqual(self.gym.occupied, 10)
