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

    def test_partial_frame_timeout(self):
        a, b = socket.socketpair()
        with a, b:
            fd = a.fileno()
            code = f"import session;session.TIMEOUT=.15;session.session({fd},{fd},True)"
            with subprocess.Popen([sys.executable, "-c", code], pass_fds=(fd,),
                                  stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=subprocess.PIPE) as proc:
                try:
                    os.write(b.fileno(), b"terminal-chat/2\nM unfinished")
                    self.assertNotEqual(proc.wait(4), 0)
                    self.assertIn(b"TimeoutError", proc.stderr.read())
                finally:
                    proc.kill()

    def test_reverse_during_stall(self):
        import select
        import tempfile
        # Prefill the outbound pipe. The reverse path must still make progress.
        incoming, source = os.pipe()
        sink, outgoing = os.pipe()
        self.addCleanup(lambda: [os.close(fd) for fd in (incoming, source, sink, outgoing)])
        with transport.nonblocking(outgoing):
            with self.assertRaises(BlockingIOError):
                while True:
                    os.write(outgoing, bytes(4096))
        with tempfile.TemporaryFile() as stdin:
            stdin.write((b'x'*4096+b'\n')*64)
            stdin.seek(0)
            code = f"import session;session.session({incoming},{outgoing})"
            with subprocess.Popen([sys.executable, "-c", code], pass_fds=(incoming, outgoing),
                                  stdin=stdin, stdout=subprocess.PIPE, bufsize=0) as proc:
                try:
                    os.write(source, b"terminal-chat/2\n")
                    self.assertIn(b"Connected", proc.stdout.readline())
                    # Wait until the child has admitted at least 16 full frames.
                    import time
                    until = time.monotonic()+3
                    while stdin.tell() < 17*4096 and time.monotonic() < until:
                        time.sleep(.01)
                    self.assertGreaterEqual(stdin.tell(), 17*4096)
                    os.write(source, b"M reverse\n")
                    self.assertTrue(select.select([proc.stdout], [], [], 2)[0])
                    self.assertEqual(proc.stdout.readline(), b"peer> reverse\n")
                finally:
                    proc.kill()
