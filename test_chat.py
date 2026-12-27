import os
import tempfile
from unittest.mock import patch
import contextlib
import json
import session
import select
import socket
import subprocess
import sys
import unittest


class ChatTest(unittest.TestCase):
    def test_invalid_arguments(self):
        for args in (["-oProxyCommand=x", "/tmp/termchat-abcdefgh"],
                     ["mac", "/tmp/termchat-abc;date"]):
            result = subprocess.run([sys.executable, "chat.py", "join", "--", *args],
                                    capture_output=True)
            self.assertEqual(result.returncode, 2)
            self.assertIn(b"Invalid", result.stderr)

    def pair(self, machine=True):
        stack = contextlib.ExitStack()
        self.addCleanup(stack.close)
        left, right = socket.socketpair()
        with left, right:
            def launch(code, sock=None, **opts):
                fds = () if sock is None else (sock.fileno(),)
                proc = stack.enter_context(subprocess.Popen(
                    [sys.executable, "-c", "import chat,session;" + code],
                    pass_fds=fds, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                    bufsize=0, **opts))
                stack.callback(proc.kill)
                return proc
            fd = left.fileno()
            host = launch(f"session.session({fd},{fd},{machine})", left)
            bridge = launch(f"chat.bridge({right.fileno()})", right)
            rx, tx = bridge.stdout.fileno(), bridge.stdin.fileno()
            peer = stack.enter_context(subprocess.Popen(
                [sys.executable, "-c", f"import session;session.session({rx},{tx},{machine})"],
                pass_fds=(rx, tx), stdin=subprocess.PIPE, stdout=subprocess.PIPE, bufsize=0))
            stack.callback(peer.kill)
            bridge.stdin.close()
            bridge.stdout.close()
        for proc in (host, peer):
            self.assertIn(b"ready" if machine else b"Connected", self.read(proc))
        return host, peer, bridge

    def read(self, proc):
        self.assertTrue(select.select([proc.stdout], [], [], 4)[0])
        return proc.stdout.readline()

    def test_terminal(self):
        host, peer, bridge = self.pair(False)
        peer.stdin.write("café\033[2J\n".encode())
        self.assertEqual(self.read(host), "peer> café�[2J\n".encode())
        host.stdin.write(b"//quit\n/quit\n")
        self.assertEqual(self.read(peer), b"peer> /quit\n")
        for proc in (host, peer, bridge):
            self.assertEqual(proc.wait(4), 0)

    def test_dots(self):
        host, peer, bridge = self.pair()
        for sender, receiver in ((host, peer), (peer, host)):
            sender.stdin.write(b'{"text":"/quit"}\n' * 100)
            for n in range(1, 101):
                self.assertEqual(json.loads(self.read(receiver)),
                                 dict(event="message", text="/quit", id=n))
                self.assertEqual(json.loads(self.read(sender)), dict(event="delivered", id=n))
        host.stdin.close()
        for proc in (host, peer):
            self.assertEqual(json.loads(self.read(proc)), dict(event="closed"))
        for proc in (host, peer, bridge):
            self.assertEqual(proc.wait(4), 0)

    def test_framing(self):
        buf = bytearray()
        self.assertEqual(list(session.lines(buf, b"ab", 3)), [])
        self.assertEqual(list(session.lines(buf, b"c\nd\n", 3)), [b"abc", b"d"])
        for raw in (b"abcd", b"abcd\n"):
            with self.assertRaises(ValueError):
                list(session.lines(bytearray(), raw, 3))

    def test_stalled_transport(self):
        r, w = os.pipe()
        try:
            with patch.object(session, "TIMEOUT", 0.05):
                with self.assertRaises(TimeoutError):
                    session.write(w, bytes(2**22))
            self.assertTrue(os.get_blocking(w))
        finally:
            os.close(r)
            os.close(w)

    def test_fake_room(self):
        with tempfile.TemporaryDirectory() as room:
            os.symlink("/dev/null", room + "/chat")
            result = subprocess.run([sys.executable, "-c",
                                     "import chat,sys; chat.enter_room(sys.argv[1])", room],
                                    capture_output=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(b"Invalid room socket", result.stderr)

    def test_wrong_protocol(self):
        code = "import session; session.session(0,1,True)"
        proc = subprocess.run([sys.executable, "-c", code], input=b"old version\n",
                              capture_output=True, timeout=3)
        self.assertNotEqual(proc.returncode, 0)
        self.assertNotIn(b"ready", proc.stdout)

    def test_unsent_input(self):
        left, right = socket.socketpair()
        with left, right:
            fd = left.fileno()
            with subprocess.Popen([sys.executable, "-c",
                                   f"import session;session.WINDOW=4;session.session({fd},{fd})"],
                                  pass_fds=(fd,), stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE) as proc:
                right.settimeout(3)
                try:
                    os.write(right.fileno(), session.HELLO + b"\n")
                    proc.stdin.write(b"x\n" * 10)
                    proc.stdin.flush()
                    with right.makefile("rb") as stream:
                        self.assertEqual(stream.readline(), session.HELLO + b"\n")
                        for _ in range(4):
                            self.assertEqual(stream.readline(), b"M x\n")
                        os.write(right.fileno(), b"A\n" * 4 + b"Q\nF\n")
                        self.assertNotEqual(proc.wait(3), 0)
                        self.assertIn(b"unsent input", proc.stderr.read())
                finally:
                    proc.kill()

    def test_final_line_without_newline(self):
        host, peer, bridge = self.pair()
        peer.stdin.write(b'{"text":"last"}')
        peer.stdin.close()
        self.assertEqual(json.loads(self.read(host))["text"], "last")
        self.assertEqual(json.loads(self.read(peer))["event"], "delivered")
        for proc in (host, peer, bridge):
            self.assertEqual(proc.wait(4), 0)

    def test_boundaries(self):
        buf = bytearray()
        raw = "€".encode()
        self.assertEqual(list(session.lines(buf, raw[:1], 3)), [])
        self.assertEqual(list(session.lines(buf, raw[1:] + b"\n\nx\ny", 3)),
                         [raw, b"", b"x"])
        self.assertEqual(buf, b"y")
        with self.assertRaises(ValueError):
            list(session.lines(buf, b"123\n", 3))

    def test_malformed_utf8(self):
        proc = subprocess.run([sys.executable, "-c",
                               "import session; session.session(0,1,True)"],
                              input=session.HELLO + b"\nM \xff\n", capture_output=True, timeout=4)
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn(b"UnicodeDecodeError", proc.stderr)
