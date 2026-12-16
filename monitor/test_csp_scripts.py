import re
from pathlib import Path

from django.conf import settings
from django.test import SimpleTestCase

from .middleware import SecurityHeadersMiddleware

INLINE_SCRIPT = re.compile(r"<script(?![^>]*\bsrc=)[^>]*>", re.I)


class NoInlineScriptTests(SimpleTestCase):
    """The hub's CSP is script-src 'self', so an inline <script> is silently
    blocked. That broke the Rescue alarm, so keep every script in a file."""

    def test_csp_still_blocks_inline_scripts(self):
        self.assertIn("script-src 'self'", SecurityHeadersMiddleware.CSP)
        self.assertNotIn("unsafe-inline';", SecurityHeadersMiddleware.CSP.split("script-src")[1].split(";")[0] + ";")

    def test_templates_have_no_inline_scripts(self):
        root = Path(settings.BASE_DIR) / "templates"
        offenders = [str(p.relative_to(root)) for p in root.rglob("*.html")
                     if INLINE_SCRIPT.search(p.read_text(encoding="utf-8"))]
        self.assertEqual(offenders, [])

    def test_page_scripts_exist(self):
        js = Path(settings.BASE_DIR) / "static" / "js"
        for name in ("rescue.js", "alert-queue.js", "broadcast.js", "monitoring.js"):
            self.assertTrue((js / name).is_file(), name)
