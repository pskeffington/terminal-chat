import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import access
import pairing

CONFIG = """pubkeyauthentication yes
strictmodes yes
permittunnel no
authenticationmethods any
forcecommand none
permituserenvironment no
authorizedkeyscommand none
hostkey /etc/ssh/ssh_host_ed25519_key
port 22
authorizedkeysfile .ssh/authorized_keys .ssh/authorized_keys2
"""


class Restrictions(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        home = self.home = Path(folder.name)
        for context in [patch.multiple(access, HOME=home, STATE=home, SERVICE=home/"service.json"),
                        patch.object(pairing, "STATE", home),
                        patch.object(access, "inspect_server", return_value=CONFIG)]:
            context.start()
            self.addCleanup(context.stop)
        subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", home/"sample"],
                       check=True)
        key = pairing.public(home/"sample.pub")
        self.peer = dict(address="127.0.0.1", user="local", key=key, host=key)
        self.key = pairing.validate(self.peer)

    def test_restrictions(self):
        path = self.home/".ssh/authorized_keys"
        path.parent.mkdir(mode=0o700)
        path.write_text("administrative sentinel")
        pairing.save(dict(peers={self.key: self.peer}, pending=None))
        access.setup()
        access.setup()
        entry = access.service().read_text()
        self.assertIn('restrict,command="', entry)
        self.assertIn("gate "+self.key, entry)
        self.assertEqual(path.read_text(), "administrative sentinel")
        with patch.dict(os.environ, SSH_ORIGINAL_COMMAND="whoami"):
            with self.assertRaises(PermissionError):
                access.gate(self.key)
        pairing.revoke(self.key)
        access.synchronize()
        self.assertNotIn(self.peer["key"], access.service().read_text())
        with patch.dict(os.environ, SSH_ORIGINAL_COMMAND=access.COMMAND):
            with self.assertRaises(PermissionError):
                access.gate(self.key)
        access.disable()
        self.assertEqual(path.read_text(), "administrative sentinel")

    def test_unsafe(self):
        for unsafe in ("strictmodes no", "permituserenvironment yes", "forcecommand /bin/sh",
                       "acceptenv *"):
            with self.assertRaises(ValueError):
                access.server_path(CONFIG+unsafe+"\n")
        access.setup()
        access.service().write_text("external")
        with self.assertRaises(PermissionError):
            access.synchronize()
        with self.assertRaises(PermissionError):
            access.disable()

    def test_ssh_options(self):
        command = access.command(self.peer, "/tmp/pin")
        for flag in ["-T", "-x", "-a", "-oBatchMode=yes", "-oClearAllForwardings=yes",
                     "-oStrictHostKeyChecking=yes", "-oIdentityAgent=none",
                     "-oIdentitiesOnly=yes", "-oPasswordAuthentication=no"]:
            self.assertIn(flag, command)
        check = subprocess.run(command[:1]+["-G"]+command[1:], capture_output=True, check=True)
        self.assertIn(b"stricthostkeychecking true", check.stdout.replace(b"checking yes", b"checking true"))

    def test_live_revocation(self):
        import socket
        import transport
        a, b = socket.socketpair()
        with a, b:
            with self.assertRaises(PermissionError):
                transport.pump(a.fileno(), 1, lambda: False)
            self.assertTrue(os.get_blocking(a.fileno()))
