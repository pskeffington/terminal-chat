import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


class Install(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name)
        self.env = dict(os.environ, HOME=folder.name)
        self.bin = self.home / ".local/bin/termchat"
        self.state = self.home / ".config/terminal-chat"

    def call(self, *args, ok=True):
        result = subprocess.run(args, env=self.env, capture_output=True, timeout=20)
        self.assertEqual(result.returncode == 0, ok, result.stderr)
        return result.stdout

    def test_install(self):
        self.call(sys.executable, "-I", "deploy.py", "install")
        key = self.state / "identity/device.pub"
        before = key.read_bytes()
        self.call(self.bin, "install")
        self.assertEqual(key.read_bytes(), before)
        self.assertIn(b"ready", self.call(self.bin, "status"))
        self.call(self.bin, "uninstall")
        self.assertFalse(self.bin.exists())
        self.assertEqual(key.read_bytes(), before)

    def test_collision(self):
        self.bin.parent.mkdir(parents=True)
        self.bin.write_text("other")
        self.call(sys.executable, "-I", "deploy.py", "install", ok=False)
        self.assertEqual(self.bin.read_text(), "other")
