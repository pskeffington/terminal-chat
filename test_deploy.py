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

    def test_signed_update(self):
        import zipfile
        import deploy
        self.call(sys.executable, "-I", "deploy.py", "install")
        signer = self.home/"signer"
        self.call("ssh-keygen", "-q", "-N", "", "-t", "ed25519", "-f", signer)
        (self.state/"release.pub").write_text(" ".join(
            signer.with_suffix(".pub").read_text().split()[:2]))
        package = self.home/"update.zip"
        with zipfile.ZipFile(package, "w") as z:
            for name in deploy.FILES:
                z.writestr(name, b"9.9.9" if name == "VERSION" else Path(name).read_bytes())
        self.call(self.bin, "update", package, ok=False)
        self.call("ssh-keygen", "-Y", "sign", "-n", "terminal-chat-release",
                  "-f", signer, package)
        self.call(self.bin, "update", package)
        self.assertIn(b"9.9.9", self.call(self.bin, "status"))
        self.call(self.bin, "update", package, ok=False)
        self.call(self.bin, "update", "--rollback")
        self.assertNotIn(b"9.9.9", self.call(self.bin, "status"))
        package.write_bytes(b"tampered")
        self.call(self.bin, "update", package, ok=False)
        self.call(self.bin, "uninstall", "--purge-credentials")
        self.assertFalse((self.state/"identity").exists())

    def test_aliased_home(self):
        alias = self.home / "alias"
        alias.symlink_to(self.home)
        self.env["HOME"] = str(alias)
        self.call(sys.executable, "-I", "deploy.py", "install")
        self.call(self.bin, "install")

    def test_inventory_signatures(self):
        import release
        signer = self.home/"key"
        self.call("ssh-keygen", "-q", "-N", "", "-t", "ed25519", "-f", signer)
        pin = signer.with_suffix(".pub")
        pin.write_text(" ".join(pin.read_text().split()[:2]))
        item = self.home/"fixture"
        item.write_text("sample")
        sums = self.home/"SHA256SUMS"
        sums.write_bytes(release.checksums([item]))
        release.sign([item, sums], signer, pin)
        item.write_text("modified")
        self.assertNotEqual(sums.read_bytes(), release.checksums([item]))
