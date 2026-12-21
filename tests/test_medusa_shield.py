import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import core.medusa_shield as medusa_shield
from core.medusa_shield import scan_for_secrets


class MedusaShieldTests(unittest.TestCase):
    def test_reports_secret_type_and_line_without_exposing_value(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "config.txt"
            path.write_text("safe\napi_key = 'abcdefghijklmnop'\n", encoding="utf-8")

            findings = scan_for_secrets(directory)

        self.assertEqual(len(findings), 1)
        self.assertEqual(findings[0]["type"], "GENERIC_API_KEY")
        self.assertEqual(findings[0]["line"], 2)
        self.assertNotIn("abcdefghijklmnop", findings[0])

    def test_skips_unreadable_text_without_aborting_scan(self):
        with tempfile.TemporaryDirectory() as directory:
            invalid = Path(directory) / "broken.txt"
            invalid.write_bytes(b"\xff\xfe")
            readable = Path(directory) / "readable.txt"
            readable.write_text("PRIVATE_KEY: -----BEGIN RSA PRIVATE KEY-----", encoding="utf-8")

            findings = scan_for_secrets(directory)

        self.assertEqual(len(findings), 1)
        self.assertEqual(findings[0]["file"], str(readable))

    def test_reports_walk_errors_without_exposing_absolute_path(self):
        with tempfile.TemporaryDirectory() as directory:
            restricted = Path(directory) / "private" / "restricted"
            def failing_walk(path, onerror):
                onerror(PermissionError(13, "denied", str(restricted)))
                return iter(())

            with patch.object(medusa_shield.os, "walk", side_effect=failing_walk):
                findings = scan_for_secrets(directory)

        self.assertEqual(findings, [{"file": "<directorio>", "type": "SCAN_ERROR", "line": 0}])
        self.assertNotIn(str(directory), repr(findings))

    def test_medusa_menu_renders_secret_and_incomplete_scan(self):
        import contextlib
        import io
        from ui.menu import _menu_medusa_shield

        results = {
            "secrets": [
                {"file": str(Path("private") / "config.env"), "type": "GENERIC_API_KEY", "line": 7},
                {"file": "<directorio>", "type": "SCAN_ERROR", "line": 0},
            ],
            "integrity": [{"module": "core", "status": "VERIFIED", "check": "ok"}],
        }
        output = io.StringIO()
        with patch("core.medusa_shield.medusa_full_scan", return_value=results), \
             patch("builtins.input", return_value=""), \
             contextlib.redirect_stdout(output):
            _menu_medusa_shield()

        shown = output.getvalue()
        self.assertIn("GENERIC_API_KEY", shown)
        self.assertIn("config.env", shown)
        self.assertIn("INCOMPLETO", shown)
        self.assertNotIn(str(Path("private")), shown)


if __name__ == "__main__":
    unittest.main()
