import io
import tempfile
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from unittest.mock import patch

import scripts.audit_exceptions as audit_exceptions

from scripts.audit_exceptions import scan


class AuditExceptionsTests(unittest.TestCase):
    def test_report_does_not_expose_absolute_root_or_walk_error_path(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "private" / "noc" / "device"
            absolute_error_path = root / "restricted"
            finding = audit_exceptions.Finding(
                file=str(absolute_error_path), line=0, column=0,
                kind="scan_error", exception="PermissionError", source="error",
                recommendation="retry",
            )
            report = audit_exceptions.build_report(root, [finding])

        self.assertEqual(report["raiz"], ".")
        self.assertEqual(report["hallazgos"][0]["file"], "restricted")
        self.assertNotIn(str(root), str(report))

    def test_invalid_root_error_does_not_expose_absolute_path(self):
        with tempfile.TemporaryDirectory() as directory:
            missing_root = Path(directory) / "private" / "missing"
            stderr = io.StringIO()
            with redirect_stderr(stderr):
                result = audit_exceptions.main(["--root", str(missing_root)])

        self.assertEqual(result, 2)
        self.assertNotIn(str(missing_root), stderr.getvalue())
        self.assertIn("La raíz no existe", stderr.getvalue())

    def test_finds_bare_and_broad_handlers(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "sample.py").write_text(
                "try:\n    work()\nexcept:\n    pass\n\ntry:\n    work()\nexcept Exception:\n    pass\n",
                encoding="utf-8",
            )
            findings = scan(root, set())
            self.assertEqual(len(findings), 2)
            self.assertEqual(findings[0].kind, "bare_except")
            self.assertEqual(findings[1].exception, "Exception")

    def test_reads_python_source_using_declared_encoding(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "latin1.py").write_bytes(
                b"# coding: latin-1\nlabel = 'caf\xe9'\ntry:\n    work()\nexcept Exception:\n    pass\n"
            )
            findings = scan(root, set())
            self.assertEqual(len(findings), 1)
            self.assertEqual(findings[0].kind, "broad_except")
            self.assertEqual(findings[0].source, "except Exception:")

    def test_reports_syntax_errors_instead_of_silently_ignoring_file(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "broken.py").write_text("def broken(:\\n    pass\\n", encoding="utf-8")
            findings = scan(root, set())
            self.assertEqual(len(findings), 1)
            self.assertEqual(findings[0].kind, "scan_error")
            self.assertEqual(findings[0].exception, "SyntaxError")
            self.assertEqual(findings[0].line, 1)

    def test_reports_invalid_source_encoding_instead_of_silently_ignoring_file(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "binary.py").write_bytes(bytes((255, 254)))
            findings = scan(root, set())
            self.assertEqual(len(findings), 1)
            self.assertEqual(findings[0].kind, "scan_error")
            self.assertEqual(findings[0].exception, "SyntaxError")

    def test_reports_directory_walk_errors(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)

            def failing_walk(path, onerror):
                onerror(PermissionError(13, "denied", str(path / "restricted")))
                return iter(())

            with patch.object(audit_exceptions.os, "walk", side_effect=failing_walk):
                findings = audit_exceptions.scan(root, set())

            self.assertEqual(len(findings), 1)
            self.assertEqual(findings[0].kind, "scan_error")
            self.assertEqual(findings[0].exception, "PermissionError")
            self.assertEqual(findings[0].file, str(root / "restricted"))

    def test_ignores_specific_handlers_and_excluded_directories(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "good.py").write_text(
                "try:\n    work()\nexcept (OSError, ValueError):\n    pass\n",
                encoding="utf-8",
            )
            excluded = root / ".venv"
            excluded.mkdir()
            (excluded / "bad.py").write_text("try:\n    work()\nexcept:\n    pass\n", encoding="utf-8")
            findings = scan(root, {".venv"})
            self.assertEqual(findings, [])


if __name__ == "__main__":
    unittest.main()
