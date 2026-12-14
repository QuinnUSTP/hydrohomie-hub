from django.test import SimpleTestCase, TestCase

from monitor import gps
from monitor.management.commands.serial_bridge import parse_line
from monitor.models import SensorNode


class ParsePositionTests(SimpleTestCase):
    def test_valid_position(self):
        data = {"node": "node1", "lat": 8.4801, "lng": 124.6503}
        self.assertEqual(gps.parse_position(data), ("node1", 8.4801, 124.6503))

    def test_rejects_bad_values(self):
        bad = [
            None,
            {"node": "", "lat": 8.0, "lng": 124.0},
            {"node": "n", "lat": 0, "lng": 0},
            {"node": "n", "lat": 91, "lng": 124.0},
            {"node": "n", "lat": 8.0, "lng": 181},
            {"node": "n", "lat": "8.0", "lng": 124.0},
            {"node": "n", "lat": True, "lng": 124.0},
            {"node": "n", "lat": 8.0},
        ]
        for data in bad:
            self.assertIsNone(gps.parse_position(data), data)

    def test_position_line_is_not_a_reading(self):
        line = b'{"node":"node1","lat":8.48,"lng":124.65}\n'
        self.assertIsNone(parse_line(line))


class ApplyPositionTests(TestCase):
    def setUp(self):
        self.node = SensorNode.objects.create(node_id="node1", name="Test 1")

    def test_fills_empty_position(self):
        self.assertEqual(gps.apply_position(self.node, 8.4801, 124.6503), "filled")
        self.node.refresh_from_db()
        self.assertEqual((self.node.latitude, self.node.longitude), (8.4801, 124.6503))

    def test_keeps_manual_position_without_use_gps(self):
        self.node.latitude, self.node.longitude = 8.5, 124.6
        self.node.save()
        self.assertIsNone(gps.apply_position(self.node, 8.4801, 124.6503))
        self.node.refresh_from_db()
        self.assertEqual((self.node.latitude, self.node.longitude), (8.5, 124.6))

    def test_updates_when_use_gps_is_on(self):
        self.node.latitude, self.node.longitude = 8.5, 124.6
        self.node.use_gps = True
        self.node.save()
        self.assertEqual(gps.apply_position(self.node, 8.4801, 124.6503), "updated")
        self.node.refresh_from_db()
        self.assertEqual((self.node.latitude, self.node.longitude), (8.4801, 124.6503))

    def test_ignores_small_jitter(self):
        self.node.latitude, self.node.longitude = 8.4801, 124.6503
        self.node.use_gps = True
        self.node.save()
        self.assertIsNone(gps.apply_position(self.node, 8.480110, 124.650310))
