"""Water level fill on the Monitoring cards (theme phase 3).

The fill is drawn from real data only: 0% is the river bed and 100% is the
sensor, using the node's sensor height. Without a sensor height or an echo
there is no fill, so the card never shows a made-up level.
"""
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from .models import AlertThreshold, SensorNode
from .roles import OPERATOR, set_role
from .services import save_reading


class LevelFillApiTests(TestCase):
    def setUp(self):
        user = get_user_model().objects.create_user("official", password="official")
        set_role(user, OPERATOR)
        self.client.login(username="official", password="official")
        self.node = SensorNode.objects.create(node_id="Z1", name="Zone", sensor_height_cm=200)
        AlertThreshold.objects.create(node=self.node, alert_distance_cm=50)

    def data(self):
        return self.client.get(reverse("api-status")).json()["nodes"][0]

    def test_level_and_percent_from_sensor_height(self):
        save_reading(self.node, 120.0, False)
        d = self.data()
        self.assertEqual(d["sensor_height_cm"], 200)
        self.assertEqual(d["level_cm"], 80.0)
        self.assertEqual(d["level_pct"], 40.0)
        self.assertEqual(d["alert_pct"], 75.0)

    def test_no_sensor_height_means_no_fill(self):
        SensorNode.objects.filter(pk=self.node.pk).update(sensor_height_cm=None)
        save_reading(self.node, 120.0, False)
        d = self.data()
        self.assertIsNone(d["level_cm"])
        self.assertIsNone(d["level_pct"])
        self.assertIsNone(d["alert_pct"])

    def test_no_echo_keeps_alert_line_but_no_level(self):
        save_reading(self.node, None, False)
        d = self.data()
        self.assertIsNone(d["level_pct"])
        self.assertEqual(d["alert_pct"], 75.0)

    def test_level_is_clamped(self):
        save_reading(self.node, 260.0, False)  # echo further than the bed
        self.assertEqual(self.data()["level_pct"], 0.0)
        save_reading(self.node, 0.0, False)  # water at the sensor
        self.assertEqual(self.data()["level_pct"], 100.0)

    def test_monitoring_page_loads_script(self):
        page = self.client.get(reverse("dashboard"))
        self.assertContains(page, "js/monitoring.js")
