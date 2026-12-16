"""Risk gauge on the Monitoring page (theme phase 3 step 3).

The gauge is drawn by monitoring.js from /api/status/. These tests pin the
markup it needs, its accessible label, and that the flood banner stays above it.
"""
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from .roles import OPERATOR, set_role


class RiskGaugeMarkupTests(TestCase):
    def setUp(self):
        user = get_user_model().objects.create_user("official", password="official")
        set_role(user, OPERATOR)
        self.client.login(username="official", password="official")
        self.html = self.client.get(reverse("dashboard")).content.decode()

    def test_gauge_is_present_and_hidden_until_data(self):
        self.assertIn('id="risk-gauge" class="card shadow-sm mb-3 risk-gauge d-none"', self.html)
        for part in ("gauge-value", "gauge-needle", "gauge-alert", "gauge-num"):
            self.assertIn(part, self.html)

    def test_gauge_has_an_accessible_label(self):
        self.assertIn('role="img" aria-labelledby="gauge-label"', self.html)
        self.assertIn('id="gauge-label"', self.html)

    def test_flood_banner_stays_above_the_gauge(self):
        self.assertLess(self.html.index('id="alert-banner"'), self.html.index('id="risk-gauge"'))

    def test_gauge_motion_is_off_for_reduced_motion(self):
        js = open("static/js/monitoring.js", encoding="utf-8").read()
        self.assertIn("prefers-reduced-motion: reduce", js)
