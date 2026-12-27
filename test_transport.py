import os
import socket
import subprocess
import sys
import unittest
from unittest.mock import patch

import transport


class TransportTests(unittest.TestCase):
    def test_interrupted_partial(self):
        out = transport.Output(1, 1)
        done = []
        out.put(b"abcdef", lambda: done.append(True))
        with patch("transport.os.write", side_effect=[InterruptedError(), 2, BlockingIOError(), 4]) as write:
            for remaining in (6, 4, 4, 0):
                out.flush()
                self.assertEqual(out.size, remaining)
                self.assertEqual(bool(done), remaining == 0)
            self.assertEqual(bytes(write.call_args.args[1]), b"cdef")

    def test_stalled_consumer_no_early_ack(self):
        a, b = socket.socketpair()
        with a, b:
            fd = a.fileno()
            code = f"import session;session.TIMEOUT=.25;session.session({fd},{fd},True)"
            with subprocess.Popen([sys.executable, "-c", code], pass_fds=(fd,),
                                  stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=subprocess.PIPE) as proc:
                try:
                    a.close()
                    os.write(b.fileno(), b"terminal-chat/2\n")
                    self.assertIn(b"ready", proc.stdout.readline())
                    # Fill the stdout pipe by emitting escaped control bytes.
                    os.write(b.fileno(), (b"M " + bytes(4096) + b"\n") * 8)
                    self.assertNotEqual(proc.wait(4), 0)
                    self.assertIn(b"TimeoutError", proc.stderr.read())
                    data = os.read(b.fileno(), 4096)
                    self.assertEqual(data.count(b"A\n"), proc.stdout.read().count(b"\n"))
                finally:
                    proc.kill()

    def test_eof(self):
        result = subprocess.run([sys.executable, "-c", "import session;session.session(0,1)"],
                                input=b"terminal-chat/2\n", capture_output=True, timeout=4)
        self.assertIn(b"Connection lost", result.stderr)
