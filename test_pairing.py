from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import pairing


class Pairing(unittest.TestCase):
    def setUp(self):
        for name in ("alice", "bob"):
            tmp = tempfile.TemporaryDirectory()
            self.addCleanup(tmp.cleanup)
            path = Path(tmp.name)
            setattr(self, name, path)
            (path/"identity").mkdir()
            for target in (path/"identity/device", path/"host"):
                subprocess.run(["ssh-keygen", "-t", "ed25519", "-q", "-N", "", "-f", target],
                               check=True)

    def use(self, path):
        return patch.multiple(pairing, STATE=path, HOST_KEY=path/"host.pub")

    def test_roundtrip(self):
        with self.use(self.alice):
            token = pairing.invite("alice.local")
        with self.use(self.bob):
            with self.assertRaises(ValueError):
                pairing.accept(token, lambda _: False)
            reply = pairing.accept(token, bool, "bob.local")
            self.assertFalse(pairing.load()["peers"])
        with self.use(self.alice):
            receipt = pairing.accept(reply, bool)
            with self.assertRaises(ValueError):
                pairing.accept(reply, bool)
        with self.use(self.bob):
            bad = pairing.encode(dict(kind="receipt", signature="invalid"))
            with self.assertRaises(subprocess.CalledProcessError):
                pairing.accept(bad, bool)
            pairing.accept(receipt, bool)
            with self.assertRaises(ValueError):
                pairing.accept(receipt, bool)
            key = next(iter(pairing.load()["peers"]))
            pairing.revoke(key)
            self.assertFalse(pairing.load()["peers"])

    def test_expiry(self):
        with self.use(self.alice):
            token = pairing.invite("127.0.0.1")
            with patch("pairing.time.time", return_value=10**10):
                with self.assertRaises(ValueError):
                    pairing.decode(token)
            with self.assertRaises(ValueError):
                pairing.local("x;bad")
            for card in ("TC1.!", "TC1.e30=", "bad"):
                with self.assertRaises(ValueError):
                    pairing.decode(card)
