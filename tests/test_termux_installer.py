import os
import subprocess
import tempfile
import unittest
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]


class TermuxInstallerTests(unittest.TestCase):
    def test_termux_installs_launcher_to_prefix_without_creating_venv(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            home = root / "home"
            prefix = root / "data" / "com.termux" / "files" / "usr"
            bin_dir = prefix / "bin"
            home.mkdir()
            bin_dir.mkdir(parents=True)
            env = os.environ.copy()
            env.update({
                "HOME": str(home),
                "PREFIX": str(prefix),
                "TERMUX_VERSION": "test",
                "PATH": f"{bin_dir}{os.pathsep}{env.get('PATH', '')}",
            })

            result = subprocess.run(
                ["bash", str(PROJECT_ROOT / "instalar.sh")],
                cwd=PROJECT_ROOT,
                env=env,
                text=True,
                capture_output=True,
                timeout=30,
            )

            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            installed = bin_dir / "visor"
            self.assertTrue(installed.is_symlink())
            self.assertEqual(installed.resolve(), (PROJECT_ROOT / "visor").resolve())
            self.assertIn("Termux detectado", result.stdout)
            self.assertFalse((PROJECT_ROOT / ".venv").exists())
            self.assertNotIn(".local", str(installed))

            version = subprocess.run(
                [str(installed), "--version"],
                cwd=root,
                env=env,
                text=True,
                capture_output=True,
                timeout=10,
            )
            self.assertEqual(version.returncode, 0, version.stdout + version.stderr)
            self.assertIn("Versión:", version.stdout)

    def test_termux_does_not_overwrite_an_existing_command(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            home = root / "home"
            prefix = root / "data" / "com.termux" / "files" / "usr"
            bin_dir = prefix / "bin"
            home.mkdir()
            bin_dir.mkdir(parents=True)
            existing = bin_dir / "visor"
            existing.write_text("user command", encoding="utf-8")
            env = os.environ.copy()
            env.update({
                "HOME": str(home),
                "PREFIX": str(prefix),
                "TERMUX_VERSION": "test",
                "PATH": f"{bin_dir}{os.pathsep}{env.get('PATH', '')}",
            })

            result = subprocess.run(
                ["bash", str(PROJECT_ROOT / "instalar.sh")],
                cwd=PROJECT_ROOT,
                env=env,
                text=True,
                capture_output=True,
                timeout=30,
            )

            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(existing.read_text(encoding="utf-8"), "user command")
            self.assertIn("no se sobrescribió", result.stderr)


if __name__ == "__main__":
    unittest.main()
