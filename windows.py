"""Exercise the real sender against a synthetic delayed ACK peer."""
from collections import deque
from concurrent.futures import ThreadPoolExecutor
import json
import os
import select
import socket
import subprocess
import sys
from time import monotonic

from bench import metadata, percentiles
from session import HELLO, lines

COUNT = 128


def measure(pair):
    window, ms = pair
    left, right = socket.socketpair()
    with left, right:
        fd = left.fileno()
        code = (f"import session;session.WINDOW={window};"
                f"session.session({fd},{fd},True)")
        with subprocess.Popen([sys.executable, "-c", code], pass_fds=(fd,),
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE) as proc:
            try:
                left.close()
                peer = right.fileno()
                os.write(peer, HELLO+b"\n")
                if json.loads(proc.stdout.readline())["event"] != "ready":
                    raise RuntimeError("No handshake")
                proc.stdin.write(b'{"text":"abcdefgh"}\n'*COUNT)
                proc.stdin.flush()
                start = monotonic()
                pending = deque()
                buf = bytearray()
                latency = []
                peak = 0
                while len(latency) < COUNT:
                    now = monotonic()
                    if now-start > 60:
                        raise TimeoutError(pair)
                    acks = 0
                    while pending and pending[0]+ms/1000 <= now:
                        latency.append((now-pending.popleft())*1000)
                        acks += 1
                    if acks:
                        os.write(peer, b"A\n"*acks)
                        continue
                    timeout = max(0, pending[0]+ms/1000-now) if pending else 5
                    if select.select([peer], [], [], timeout)[0]:
                        for frame in lines(buf, os.read(peer, 4096), 4098):
                            if frame == HELLO:
                                continue
                            if frame != b"M abcdefgh":
                                raise ValueError(frame)
                            pending.append(monotonic())
                            peak = max(peak, len(pending))
                elapsed = monotonic()-start
                for n in range(1, COUNT+1):
                    if json.loads(proc.stdout.readline()) != dict(event="delivered", id=n):
                        raise ValueError("ACK order")
                proc.stdin.close()
                if os.read(peer, 2) != b"Q\n":
                    raise ValueError("Shutdown")
                os.write(peer, b"Q\nF\n")
                if proc.wait(4):
                    raise RuntimeError("Bad exit")
                return dict(window=window, rtt_ms=ms, msg_s=round(COUNT/elapsed, 2),
                            ack_delay_ms=percentiles(latency), peak_frames=peak,
                            peak_outstanding_wire_bytes=11*peak)
            finally:
                proc.kill()


if __name__ == "__main__":
    cases = [(w, r) for r in (250, 100, 50, 10, 1) for w in (1, 4, 8, 16, 32, 64)]
    with ThreadPoolExecutor(max_workers=5) as pool:
        print(json.dumps(dict(metadata=metadata(), messages=COUNT,
                              simulated=list(pool.map(measure, cases))), indent=2))
