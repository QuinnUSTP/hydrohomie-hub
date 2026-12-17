from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from .roles import OPERATOR, set_role


class LiveRefreshTests(TestCase):
    def test_script_exists(self):
        self.assertTrue((Path(settings.BASE_DIR) / "static" / "js" / "live.js").is_file())

    def test_sms_log_refreshes_itself(self):
        user = get_user_model().objects.create_user("operator", password="x-pass-123-long")
        set_role(user, OPERATOR)
        self.client.force_login(user)
        html = self.client.get(reverse("sms-log")).content.decode()
        self.assertIn('id="live-list" data-live="5"', html)
        self.assertIn("js/live.js", html)

    def test_list_pages_are_marked_live(self):
        root = Path(settings.BASE_DIR) / "templates" / "monitor"
        for name in ("smslog_list", "resident_list", "rescue_list", "audit_list",
                     "node_list", "user_list", "center_list"):
            self.assertIn('data-live="5"', (root / f"{name}.html").read_text(encoding="utf-8"), name)
