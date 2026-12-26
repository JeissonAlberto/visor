import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import core.medusa_shield as medusa_shield
from core.medusa_shield import scan_for_secrets


class MedusaShieldTests(unittest.TestCase):
    def test_integrity_audit_reports_presence_only_not_verified_content(self):
        with tempfile.TemporaryDirectory() as directory:
            original_cwd = Path.cwd()
            try:
                import os
                os.chdir(directory)
                Path("core").mkdir()
                Path("config").write_text("not a directory", encoding="utf-8")
                results = medusa_shield.audit_ai_integrity()
            finally:
                os.chdir(original_cwd)

        self.assertEqual(
            results,
            [
                {"module": "core", "status": "PRESENT", "check": "Directorio presente; contenido no verificado"},
                {"module": "config", "status": "MISSING", "check": "Directorio crítico no encontrado"},
                {"module": "ui", "status": "MISSING", "check": "Directorio crítico no encontrado"},
            ],
        )
        self.assertNotIn("VERIFIED", repr(results))

    def test_reports_secret_type_and_line_without_exposing_value(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "config.txt"
            path.write_text("safe\napi_key = 'abcdefghijklmnop'\n", encoding="utf-8")

            findings = scan_for_secrets(directory)

        self.assertEqual(len(findings), 1)
        self.assertEqual(findings[0]["type"], "GENERIC_API_KEY")
        self.assertEqual(findings[0]["line"], 2)
        self.assertNotIn("abcdefghijklmnop", findings[0])

    def test_detects_fine_grained_github_token_without_exposing_value(self):
        token = "github_pat_" + "A" * 82
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "credentials.txt"
            path.write_text(f"token={token}", encoding="utf-8")

            findings = scan_for_secrets(directory)

        self.assertEqual(
            findings,
            [{"file": str(path), "type": "GITHUB_FINE_GRAINED_TOKEN", "line": 1}],
        )
        self.assertNotIn(token, repr(findings))

    def test_does_not_flag_truncated_fine_grained_github_token(self):
        token = "github_pat_" + "A" * 81
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "example.txt"
            path.write_text(f"token={token}", encoding="utf-8")

            findings = scan_for_secrets(directory)

        self.assertEqual(findings, [])

    def test_skips_unreadable_text_without_aborting_scan(self):
        with tempfile.TemporaryDirectory() as directory:
            invalid = Path(directory) / "broken.txt"
            invalid.write_bytes(b"\xff\xfe")
            readable = Path(directory) / "readable.txt"
            readable.write_text("PRIVATE_KEY: -----BEGIN RSA PRIVATE KEY-----", encoding="utf-8")

            findings = scan_for_secrets(directory)

        self.assertEqual(len(findings), 2)
        errors = [finding for finding in findings if finding["type"] == "SCAN_ERROR"]
        secrets = [finding for finding in findings if finding["type"] == "PRIVATE_KEY"]
        self.assertEqual(errors[0]["file"], str(invalid))
        self.assertEqual(secrets[0]["file"], str(readable))

    def test_reports_unreadable_files_as_incomplete_without_aborting(self):
        with tempfile.TemporaryDirectory() as directory:
            private_dir = Path(directory) / "private"
            private_dir.mkdir()
            unreadable = private_dir / "config.txt"
            unreadable.write_text("safe", encoding="utf-8")
            readable = private_dir / "readable.txt"
            readable.write_text("PRIVATE_KEY: -----BEGIN RSA PRIVATE KEY-----", encoding="utf-8")

            def failing_open(path, *args, **kwargs):
                if str(path) == str(unreadable):
                    raise PermissionError(13, "denied", str(unreadable))
                return original_open(path, *args, **kwargs)

            original_open = open
            with patch("builtins.open", side_effect=failing_open):
                findings = scan_for_secrets(directory)

        self.assertEqual(len(findings), 2)
        self.assertEqual(findings[0]["type"], "SCAN_ERROR")
        self.assertEqual(findings[0]["file"], str(unreadable))
        self.assertEqual(findings[1]["type"], "PRIVATE_KEY")
        self.assertNotIn("denied", repr(findings))

    def test_scans_supported_extensions_case_insensitively(self):
        with tempfile.TemporaryDirectory() as directory:
            uppercase = Path(directory) / "credentials.JSON"
            uppercase.write_text(
                "PRIVATE_KEY: -----BEGIN RSA PRIVATE KEY-----", encoding="utf-8"
            )

            findings = scan_for_secrets(directory)

        self.assertEqual(
            findings,
            [{"file": str(uppercase), "type": "PRIVATE_KEY", "line": 1}],
        )

    def test_scans_github_metadata_like_directory_but_skips_git_and_dependencies(self):
        with tempfile.TemporaryDirectory() as directory:
            github_docs = Path(directory) / ".github"
            github_docs.mkdir()
            (github_docs / "workflow.md").write_text(
                "PRIVATE_KEY: -----BEGIN RSA PRIVATE KEY-----", encoding="utf-8"
            )
            git_metadata = Path(directory) / ".git"
            git_metadata.mkdir()
            (git_metadata / "config.txt").write_text(
                "PRIVATE_KEY: -----BEGIN RSA PRIVATE KEY-----", encoding="utf-8"
            )
            dependencies = Path(directory) / "node_modules" / "pkg"
            dependencies.mkdir(parents=True)
            (dependencies / "config.txt").write_text(
                "PRIVATE_KEY: -----BEGIN RSA PRIVATE KEY-----", encoding="utf-8"
            )

            findings = scan_for_secrets(directory)

        self.assertEqual(
            findings,
            [{"file": str(github_docs / "workflow.md"), "type": "PRIVATE_KEY", "line": 1}],
        )

    def test_skips_symlink_as_scan_root_instead_of_walking_its_target(self):
        with tempfile.TemporaryDirectory() as parent, tempfile.TemporaryDirectory() as outside:
            credential = Path(outside) / "credential.txt"
            credential.write_text(
                "PRIVATE_KEY: -----BEGIN RSA PRIVATE KEY-----", encoding="utf-8"
            )
            root_link = Path(parent) / "scan-root"
            try:
                root_link.symlink_to(outside, target_is_directory=True)
            except (NotImplementedError, OSError) as exc:
                self.skipTest(f"symlinks unavailable: {exc}")

            self.assertEqual(
                scan_for_secrets(root_link),
                [{"file": str(root_link), "type": "SCAN_SKIPPED", "line": 0}],
            )

    def test_skips_file_symlink_to_content_outside_scan_root(self):
        with tempfile.TemporaryDirectory() as directory, tempfile.TemporaryDirectory() as outside:
            outside_file = Path(outside) / "credentials.txt"
            outside_file.write_text(
                "PRIVATE_KEY: -----BEGIN RSA PRIVATE KEY-----", encoding="utf-8"
            )
            link = Path(directory) / "external.txt"
            try:
                link.symlink_to(outside_file)
            except (NotImplementedError, OSError) as exc:
                self.skipTest(f"symlinks unavailable: {exc}")

            self.assertEqual(
                scan_for_secrets(directory),
                [{"file": str(link), "type": "SCAN_SKIPPED", "line": 0}],
            )

    def test_reports_directory_symlinks_skipped_without_walking_outside_root(self):
        with tempfile.TemporaryDirectory() as directory, tempfile.TemporaryDirectory() as outside:
            outside_dir = Path(outside)
            (outside_dir / "credential.txt").write_text(
                "PRIVATE_KEY: -----BEGIN RSA PRIVATE KEY-----", encoding="utf-8"
            )
            link = Path(directory) / "external-dir"
            try:
                link.symlink_to(outside_dir, target_is_directory=True)
            except (NotImplementedError, OSError) as exc:
                self.skipTest(f"directory symlinks unavailable: {exc}")

            findings = scan_for_secrets(directory)

        self.assertEqual(
            findings,
            [{"file": str(link), "type": "SCAN_SKIPPED", "line": 0}],
        )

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
                {"file": "/private/test-root/restricted/config.env", "type": "SCAN_ERROR", "line": 0},
                {"file": "private/external.txt", "type": "SCAN_SKIPPED", "line": 0},
            ],
            "integrity": [{"module": "core", "status": "PRESENT", "check": "Directorio presente; contenido no verificado"}],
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
        self.assertIn("OMITIDO", shown)
        self.assertIn("external.txt", shown)
        self.assertIn("config.env", shown)
        self.assertNotIn("test-root", shown)
        self.assertNotIn(str(Path("private")), shown)
        self.assertIn("PRESENCIA DE MÓDULOS", shown)
        self.assertIn("no verifica integridad de archivos", shown)


if __name__ == "__main__":
    unittest.main()
