import io
import json
import tempfile
import urllib.error
from pathlib import Path
from unittest import mock

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import SimpleTestCase, override_settings
from dotenv import dotenv_values

URLOPEN = "monitor.management.commands.enroll_device.urllib.request.urlopen"
TOKEN = "hh_abcd1234_" + "x" * 40


class FakeResponse:
    def __init__(self, payload):
        self.payload = json.dumps(payload).encode("utf-8")

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def read(self, size=-1):
        return self.payload


def http_error(code, payload):
    return urllib.error.HTTPError(
        "https://example.test/", code, "error", {}, io.BytesIO(json.dumps(payload).encode("utf-8")))


class EnrollDeviceTests(SimpleTestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        override = override_settings(DATA_DIR=self.dir, PUBLIC_SITE_URL="https://hydrohomie.example.app")
        override.enable()
        self.addCleanup(override.disable)

    def run_command(self, *args):
        out = io.StringIO()
        call_command("enroll_device", *args, stdout=out)
        return out.getvalue()

    def saved_token(self):
        return dotenv_values(self.dir / ".env").get("PUBLIC_SITE_TOKEN")

    def test_saves_the_token_and_never_prints_it(self):
        with mock.patch(URLOPEN, return_value=FakeResponse({"ok": True, "token": TOKEN})) as opened:
            output = self.run_command("--code", "ABCD-EFGH", "--name", "Laptop 1")
        self.assertEqual(self.saved_token(), TOKEN)
        self.assertNotIn(TOKEN, output)
        request = opened.call_args[0][0]
        self.assertEqual(request.full_url, "https://hydrohomie.example.app/api/device/v1/enroll/")
        self.assertEqual(json.loads(request.data), {"code": "ABCD-EFGH", "device_name": "Laptop 1"})

    def test_a_refused_code_changes_nothing(self):
        refused = http_error(400, {"ok": False, "error": "invalid or expired code"})
        with mock.patch(URLOPEN, side_effect=refused):
            with self.assertRaises(CommandError) as caught:
                self.run_command("--code", "WRONG")
        self.assertIn("invalid or expired code", str(caught.exception))
        self.assertIsNone(self.saved_token())

    def test_an_unreachable_site_changes_nothing(self):
        with mock.patch(URLOPEN, side_effect=urllib.error.URLError("no route")):
            with self.assertRaises(CommandError):
                self.run_command("--code", "ABCD")
        self.assertIsNone(self.saved_token())

    def test_a_token_in_the_wrong_format_is_not_saved(self):
        with mock.patch(URLOPEN, return_value=FakeResponse({"ok": True, "token": "not-a-device-token"})):
            with self.assertRaises(CommandError):
                self.run_command("--code", "ABCD")
        self.assertIsNone(self.saved_token())

    def test_plain_http_to_a_remote_site_is_refused(self):
        with override_settings(PUBLIC_SITE_URL="http://hydrohomie.example.app"):
            with mock.patch(URLOPEN) as opened:
                with self.assertRaises(CommandError):
                    self.run_command("--code", "ABCD")
        opened.assert_not_called()

    def test_a_missing_site_address_is_refused(self):
        with override_settings(PUBLIC_SITE_URL=""):
            with self.assertRaises(CommandError):
                self.run_command("--code", "ABCD")
