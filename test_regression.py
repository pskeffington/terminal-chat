import contextlib
import json
import os
from pathlib import Path
import random
import select
import socket
import subprocess
import sys
import tempfile
import unittest

import session


class Regression(unittest.TestCase):
    def test_random_frames(self):
        rng = random.Random(42)
        frames = [b"", b"M " + b"a" * 4096, "M 😄".encode()]
        frames += [bytes(rng.randrange(32, 127) for _ in range(rng.randrange(64)))
                   for _ in range(1000)]
        data = b"\n".join(frames) + b"\n"
        for maximum in (1, 7, 1024, 4096):
            buf = bytearray()
            out = []
            pos = 0
            while pos < len(data):
                step = rng.randint(1, maximum)
                out.extend(session.lines(buf, data[pos:pos+step], 4098))
                pos += step
            self.assertFalse(buf)
            self.assertEqual(out, frames)

    def test_v2_transcript(self):
        a, b = socket.socketpair()
        with a, b:
            fd = a.fileno()
            with subprocess.Popen([sys.executable, "-c", f"import session;session.session({fd},{fd},True)"],
                                  pass_fds=(fd,), stdin=subprocess.PIPE, stdout=subprocess.PIPE) as p:
                try:
                    p.stdin.close()
                    os.write(b.fileno(), b"terminal-chat/2\nM \n")
                    b.settimeout(4)
                    with b.makefile("rb") as wire:
                        self.assertEqual(wire.readline(), b"terminal-chat/2\n")
                        self.assertCountEqual([wire.readline(), wire.readline()], [b"A\n", b"Q\n"])
                        os.write(b.fileno(), b"Q\nF\n")
                        self.assertEqual(wire.readline(), b"F\n")
                    self.assertEqual(p.wait(4), 0)
                    events = [json.loads(line) for line in p.stdout]
                    self.assertEqual([e["event"] for e in events], ["ready", "message", "closed"])
                    self.assertEqual(events[1]["text"], "")
                finally:
                    p.kill()

    def test_fd_restoration(self):
        folder = "/dev/fd" if sys.platform == "darwin" else "/proc/self/fd"
        before = len(os.listdir(folder))
        for _ in range(50):
            with contextlib.ExitStack() as stack:
                a, b = socket.socketpair()
                stack.enter_context(a)
                stack.enter_context(b)
                session.write(a.fileno(), b"test")
                self.assertTrue(os.get_blocking(a.fileno()))
                self.assertEqual(os.read(b.fileno(), 4), b"test")
        self.assertEqual(before, len(os.listdir(folder)))

    def test_room_lifecycle(self):
        with tempfile.TemporaryDirectory(dir="/tmp") as tmp, socket.socket(socket.AF_UNIX) as probe:
            try:
                probe.bind(tmp + "/probe")
            except PermissionError:
                if os.environ.get("GITHUB_ACTIONS"):
                    raise
                self.skipTest("Unix bind denied by sandbox")
        # Replace the SSH executable with the same bridge locally. No login.
        join = """
import chat, sys
launch = chat.subprocess.Popen
chat.subprocess.Popen = lambda cmd, **kw: launch(
    [sys.executable, 'chat.py', 'bridge', cmd[-1]], **kw)
sys.exit(chat.cli())
"""
        with contextlib.ExitStack() as stack:
            def start(*args):
                proc = stack.enter_context(subprocess.Popen(
                    [sys.executable, *args], stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE, bufsize=0))
                stack.callback(proc.kill)
                return proc

            def read(proc):
                self.assertTrue(select.select([proc.stdout], [], [], 5)[0])
                return json.loads(proc.stdout.readline())

            host = start("chat.py", "--json", "host")
            room = read(host)["room"]
            self.assertEqual(os.stat(room).st_mode & 0o077, 0)
            peer = start("-c", join, "--json", "join", "local", room)
            for p in (host, peer):
                self.assertEqual(read(p)["event"], "ready")
                p.stdin.write(b'{"text":"hi"}\n')
            for p in (host, peer):
                self.assertCountEqual([read(p)["event"], read(p)["event"]],
                                      ["message", "delivered"])
            for p in (host, peer):
                p.stdin.close()
            for p in (host, peer):
                self.assertEqual(read(p)["event"], "closed")
                self.assertEqual(p.wait(5), 0)
            self.assertFalse(Path(room).exists())
            host = start("chat.py", "--json", "host")
            room = read(host)["room"]
            host.terminate()
            self.assertEqual(host.wait(5), 130)
            self.assertFalse(Path(room).exists())
