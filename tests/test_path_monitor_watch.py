import contextlib
import io
import unittest
from unittest.mock import patch

from core.path_monitor import run_topology_watch


class RunTopologyWatchTests(unittest.TestCase):
    def test_expected_failure_omits_exception_detail_and_keeps_error_type(self):
        sensitive_detail = "api_key=must-not-appear /private/path"
        output = io.StringIO()
        with patch("core.path_monitor.TelemetryClient"), patch(
            "core.path_monitor.monitor_once",
            side_effect=RuntimeError(sensitive_detail),
        ), contextlib.redirect_stdout(output):
            run_topology_watch(host="192.0.2.1", cycles=1)

        text = output.getvalue()
        self.assertIn("muestra no disponible (RuntimeError; detalle omitido)", text)
        self.assertNotIn(sensitive_detail, text)
        self.assertNotIn("api_key", text)


if __name__ == "__main__":
    unittest.main()
