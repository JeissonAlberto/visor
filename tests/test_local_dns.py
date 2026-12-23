import unittest
from unittest.mock import patch
from io import StringIO
from contextlib import redirect_stdout

from core.local_dns import _addresses, local_dns, termux_wifi_connection
import core.local_dns
from ui.menu import _menu_aircrack


class LocalDNSTests(unittest.TestCase):
    def test_addresses_validate_and_deduplicate(self):
        self.assertEqual(_addresses("bad 1.1.1.1 1.1.1.1 2001:4860:4860::8888"), ["1.1.1.1", "2001:4860:4860::8888"])

    def test_addresses_preserve_ipv6_zone_ids_and_reject_invalid_scopes(self):
        self.assertEqual(
            _addresses("fe80::1%eth0 fe80::1%eth0 fe80::1%wlan0 1.1.1.1%eth0"),
            ["fe80::1%eth0", "fe80::1%wlan0"],
        )

    @patch("core.local_dns._run")
    @patch.dict("core.local_dns.os.environ", {"TERMUX_VERSION": "test"}, clear=True)
    def test_android_properties_and_empty(self, run):
        run.side_effect = ["192.168.1.1\n", "", "bad", ""]
        self.assertEqual(local_dns()[0][1], ["192.168.1.1"])
        self.assertEqual(run.call_count, 4)

    @patch("core.local_dns._run", return_value="10.0.0.1\n")
    @patch("core.local_dns.platform.system", return_value="Windows")
    @patch.dict("core.local_dns.os.environ", {}, clear=True)
    def test_windows(self, system, run):
        self.assertEqual(local_dns()[0][1], ["10.0.0.1"])
        self.assertEqual(run.call_args.args[0][:3], ["powershell", "-NoProfile", "-NonInteractive"])

    @patch("core.local_dns._run", return_value="")
    @patch("core.local_dns.Path.read_text", return_value="nameserver 127.0.0.53\n# nameserver 8.8.8.8\n")
    @patch("core.local_dns.platform.system", return_value="Linux")
    @patch.dict("core.local_dns.os.environ", {}, clear=True)
    def test_linux_stub_and_comment(self, system, read, run):
        self.assertEqual(local_dns()[0][1], ["127.0.0.53"])

    @patch("core.local_dns.subprocess.run", return_value=type("Result", (), {"stdout": '{"ssid":"Lab","bssid":"aa:bb:cc:dd:ee:ff","ip":"192.0.2.8","rssi":-42,"secret":"ignored"}', "returncode": 0})())
    @patch("core.local_dns.shutil.which", return_value="/data/data/com.termux/files/usr/bin/termux-wifi-connectioninfo")
    @patch.dict("core.local_dns.os.environ", {"TERMUX_VERSION": "test"}, clear=True)
    def test_termux_wifi_connection_uses_api_and_filters_fields(self, _which, _run):
        result = termux_wifi_connection()
        self.assertIn("SSID: Lab", result)
        self.assertIn("BSSID: aa:bb:cc:dd:ee:ff", result)
        self.assertIn("IP Wi-Fi: 192.0.2.8", result)
        self.assertIn("Señal (dBm): -42", result)
        self.assertNotIn("secret", result)
        _run.assert_called_once_with(
            ["termux-wifi-connectioninfo"], capture_output=True, text=True,
            timeout=4, check=False,
        )

    @patch("core.local_dns.subprocess.run", side_effect=__import__("subprocess").TimeoutExpired("termux-wifi-connectioninfo", 4))
    @patch("core.local_dns.shutil.which", return_value="/usr/bin/termux-wifi-connectioninfo")
    @patch.dict("core.local_dns.os.environ", {"TERMUX_VERSION": "test"}, clear=True)
    def test_termux_wifi_connection_reports_timeout(self, _which, _run):
        self.assertIn("superó el límite de 4 segundos", termux_wifi_connection())

    @patch("core.local_dns.subprocess.run", return_value=type("Result", (), {"stdout": "", "returncode": 0})())
    @patch("core.local_dns.shutil.which", return_value="/usr/bin/termux-wifi-connectioninfo")
    @patch.dict("core.local_dns.os.environ", {"TERMUX_VERSION": "test"}, clear=True)
    def test_termux_wifi_connection_reports_empty_api_response(self, _which, _run):
        self.assertIn("no devolvió información Wi-Fi válida", termux_wifi_connection())

    @patch("core.local_dns.shutil.which", return_value=None)
    @patch.dict("core.local_dns.os.environ", {"TERMUX_VERSION": "test"}, clear=True)
    def test_termux_wifi_connection_explains_missing_api(self, _which):
        self.assertIn("Termux:API no disponible", termux_wifi_connection())

    @patch("builtins.input", return_value="")
    @patch("shutil.which", return_value=None)
    def test_aircrack_missing_is_explicit(self, which, _input):
        out = StringIO()
        with redirect_stdout(out):
            _menu_aircrack()
        self.assertIn("no encontrado", out.getvalue())
        self.assertIn("no instala", out.getvalue())
        which.assert_called_once_with("aircrack-ng")


if __name__ == "__main__":
    unittest.main()
