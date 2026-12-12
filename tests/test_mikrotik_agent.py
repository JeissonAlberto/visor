import subprocess
import unittest
from unittest.mock import patch

from core.mikrotik_agent import _ssh_cmd, ping_mikrotik


class MikrotikAgentTests(unittest.TestCase):
    @patch("core.mikrotik_agent.subprocess.run")
    def test_ssh_requires_prior_host_trust_without_prompting(self, run):
        run.return_value.stdout = "router\n"
        run.return_value.returncode = 0

        result = _ssh_cmd("192.0.2.10", "admin", "unused", ":put identity", timeout=7)

        self.assertEqual(result, "router")
        command = run.call_args.args[0]
        self.assertIn("StrictHostKeyChecking=yes", command)
        self.assertIn("BatchMode=yes", command)
        self.assertNotIn("StrictHostKeyChecking=no", command)
        self.assertEqual(run.call_args.kwargs["timeout"], 9)

    @patch("core.mikrotik_agent.subprocess.run")
    def test_invalid_destination_is_rejected_locally(self, run):
        for host, user in (("", "monitor"), ("router / sede", "monitor"), ("router.local", "nombre largo")):
            self.assertEqual(_ssh_cmd(host, user, "", ":put identity"), "ERROR: SSH destination invalid")
        run.assert_not_called()

    @patch("core.mikrotik_agent.subprocess.run")
    def test_ssh_nonzero_exit_is_reported_without_returning_partial_output(self, run):
        run.return_value.stdout = "partial data"
        run.return_value.stderr = "authentication failed"
        run.return_value.returncode = 255

        result = _ssh_cmd("192.0.2.10", "admin", "unused", ":put identity")

        self.assertEqual(result, "ERROR: SSH command failed")
        self.assertNotIn("authentication failed", result)
        self.assertNotIn("partial data", result)

    @patch("core.mikrotik_agent.subprocess.run", side_effect=OSError("sensitive command details"))
    def test_ssh_os_error_does_not_echo_exception_details(self, _run):
        self.assertEqual(
            _ssh_cmd("192.0.2.10", "admin", "unused", ":put identity"),
            "ERROR: SSH command failed",
        )

    @patch("core.mikrotik_agent.subprocess.run", side_effect=subprocess.TimeoutExpired("ssh", 7))
    def test_ssh_timeout_is_reported_without_escaping(self, _run):
        result = _ssh_cmd("192.0.2.10", "admin", "unused", ":put identity", timeout=7)

        self.assertEqual(result, "ERROR: SSH command failed")

    @patch("core.mikrotik_agent.socket.socket")
    def test_ping_closes_socket_when_connection_fails(self, socket_factory):
        context = socket_factory.return_value
        socket = context.__enter__.return_value
        socket.connect_ex.side_effect = OSError("unavailable")

        self.assertFalse(ping_mikrotik("192.0.2.10"))
        context.__exit__.assert_called_once()


if __name__ == "__main__":
    unittest.main()
