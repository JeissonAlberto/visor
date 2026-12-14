import unittest
from unittest.mock import patch
from io import StringIO
from contextlib import redirect_stdout

from core.local_dns import _addresses, local_dns
from ui.menu import _menu_aircrack


class LocalDNSTests(unittest.TestCase):
    def test_addresses_validate_and_deduplicate(self):
        self.assertEqual(_addresses("bad 1.1.1.1 1.1.1.1 2001:4860:4860::8888"), ["1.1.1.1", "2001:4860:4860::8888"])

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
