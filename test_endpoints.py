"""Two disposable user homes with the real gate and an in-process SSH substitute."""
import contextlib
import json
import os
from pathlib import Path
import select
import socket
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import services
from test_access import CONFIG


class Endpoints(unittest.TestCase):
    def test_service_definitions(self):
        import plistlib
        with patch.object(services.sys, "platform", "darwin"):
            self.assertTrue(plistlib.loads(services.definition())["RunAtLoad"])
        with patch.object(services.sys, "platform", "linux"):
            self.assertIn(b"WantedBy=graphical-session.target", services.definition())
            with self.assertRaises(PermissionError):
                services.definition("/tmp/;id")

    def test_roles(self):
        with contextlib.ExitStack() as stack:
            homes = [Path(stack.enter_context(tempfile.TemporaryDirectory(dir="/tmp")))
                     for _ in range(2)]
            with socket.socket(socket.AF_UNIX) as probe:
                try:
                    probe.bind(str(homes[0]/"probe"))
                except PermissionError:
                    if os.environ.get("GITHUB_ACTIONS"):
                        raise
                    self.skipTest("Unix bind denied")
            def run(home, code, *args):
                return subprocess.check_output([sys.executable, "-c", code, *args],
                    env=dict(os.environ, HOME=str(home)), text=True, timeout=15).strip()

            for home in homes:
                run(home, "import deploy;deploy.install()")
                run(home, "import access;access.inspect_server=lambda: " + repr(CONFIG) +
                    ";access.setup()")
            code = ("import pairing,sys,access;pairing.HOST_KEY=pairing.STATE/'identity/device.pub';"
                    "print(pairing.accept(sys.argv[1],bool,'local') if len(sys.argv)>1 "
                    "else pairing.invite('local'));access.synchronize()")
            a, b = homes
            invite = run(a, code)
            response = run(b, code, invite)
            receipt = run(a, code, response)
            run(b, code, receipt)
            for first, second in [(a, b), (b, a), (a, b)]:
                def spawn(home, *args):
                    proc = stack.enter_context(subprocess.Popen(args, env=dict(os.environ, HOME=str(home)),
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE, bufsize=0))
                    stack.callback(proc.kill)
                    return proc

                def read(proc):
                    self.assertTrue(select.select([proc.stdout], [], [], 6)[0])
                    return json.loads(proc.stdout.readline())

                host = spawn(first, first/".local/bin/termchat", "--json", "host")
                self.assertEqual(read(host)["event"], "waiting")
                join = spawn(second, sys.executable, "-c", """
import os,sys,access,pairing
key=pairing.fingerprint(pairing.public(pairing.STATE/'identity/device.pub'))
os.environ.update(HOME=sys.argv[1],SSH_ORIGINAL_COMMAND=access.COMMAND)
access.command=lambda peer,pin: [sys.argv[1]+'/.local/bin/termchat','gate',key]
access.join(next(iter(pairing.load()['peers'])), True)
""", str(first))
                for p in (host, join):
                    self.assertEqual(read(p)["event"], "ready")
                    p.stdin.write(b'{"text":"testing"}\n')
                for p in (host, join):
                    self.assertCountEqual([read(p)["event"],read(p)["event"]], ["delivered","message"])
                join.stdin.close()
                for p in (host, join):
                    self.assertEqual(read(p)["event"], "closed")
                    self.assertEqual(p.wait(6), 0)
                self.assertFalse((first/".config/terminal-chat/room").exists())

    def test_service_path_and_collision(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            handler = root/"handler"
            handler.symlink_to(sys.executable)
            with self.assertRaises(PermissionError):
                services.validate(str(handler))
            path = root/"other"
            path.write_text("Existing "+str(services.BIN))
            with patch.object(services, "unit", return_value=path):
                with self.assertRaises(FileExistsError):
                    services.configure("off")
            self.assertTrue(path.exists())
