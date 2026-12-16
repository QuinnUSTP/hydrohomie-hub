"""SOS ripple on the Rescue page (theme phase 3 step 2).

NEW requests carry the sos-new class (steady highlight) and a data-request id
that rescue.js uses to ripple only requests that arrive while the page is open.
Once acknowledged, the highlight goes away.
"""
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from .help_models import HelpRequest
from .roles import OPERATOR, set_role


class SosRippleMarkupTests(TestCase):
    def setUp(self):
        self.operator = get_user_model().objects.create_user("op", password="x")
        set_role(self.operator, OPERATOR)
        self.client.force_login(self.operator)
        self.req = HelpRequest.objects.create(public_id="p1", kind="TRAPPED", resident_name="Ana")

    def test_new_request_is_highlighted_with_its_id(self):
        page = self.client.get("/dashboard/rescue/")
        self.assertContains(page, f'data-request="{self.req.pk}"')
        self.assertContains(page, "sos-new")

    def test_state_html_keeps_the_markup_for_new_rows(self):
        html = self.client.get(reverse("rescue-state")).json()["html"]
        self.assertIn(f'data-request="{self.req.pk}"', html)
        self.assertIn("sos-new", html)

    def test_highlight_goes_once_acknowledged(self):
        self.client.post(f"/dashboard/rescue/{self.req.pk}/advance/", {"current": "NEW"})
        html = self.client.get(reverse("rescue-state")).json()["html"]
        self.assertIn(f'data-request="{self.req.pk}"', html)
        self.assertNotIn("sos-new", html)

    def test_ripple_is_off_for_reduced_motion(self):
        css = open("static/css/hydrohomie.css", encoding="utf-8").read()
        reduced = css.split("@media (prefers-reduced-motion: reduce)")[1]
        self.assertIn("animation: none !important", reduced)
        self.assertIn("@keyframes hh-sos-ring", css)
