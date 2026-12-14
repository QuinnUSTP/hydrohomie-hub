import tempfile
from pathlib import Path

from django.test import SimpleTestCase, override_settings

from . import envsettings
from .control_forms import ControlSettingsForm


class GsmBackupSettingTests(SimpleTestCase):
    def test_form_has_the_checkbox(self):
        self.assertIn("gsm_backup_enabled", ControlSettingsForm().fields)

    def test_checkbox_is_saved_to_the_env_file(self):
        with tempfile.TemporaryDirectory() as tmp, override_settings(DATA_DIR=Path(tmp)):
            changed = envsettings.save({"gsm_backup_enabled": True}, "tester")
            self.assertIn("GSM_BACKUP_ENABLED", changed)
            self.assertTrue(envsettings.initial()["gsm_backup_enabled"])
            envsettings.save({"gsm_backup_enabled": False}, "tester")
            self.assertFalse(envsettings.initial()["gsm_backup_enabled"])
