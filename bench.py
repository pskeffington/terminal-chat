"""Run from repo root. Outputs JSON, no message contents."""
import argparse
import contextlib
import hashlib
import json
import math
import os
import platform
import resource
import signal
import socket
import statistics
import subprocess
import sys
import threading
import time
from pathlib import Path

import session


def metadata():
    return dict(python=platform.python_version(), os=platform.system(),
                kernel=platform.release(), arch=platform.machine(),
                head=subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
                source={p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
                        for p in ("session.py", "chat.py", "bench.py", "transport.py")})


def parser_rate(n):
    data = b"M hello\n" * n
    rates = []
    loops = 200000 // n
    for _ in range(5):
        start = time.perf_counter()
        for _ in range(loops):
            list(session.lines(bytearray(), data, session.LIMIT + 2))
        rates.append(round(n * loops / (time.perf_counter() - start)))
    return statistics.median(rates)


def percentiles(samples):
    samples.sort()
    return {f"p{p}": round(samples[math.ceil(len(samples)*p/100)-1], 3)
            for p in (50, 95, 99)}


def expect(proc, kind, **fields):
    event = json.loads(proc.stdout.readline())
    if event != dict(event=kind, **fields):
        raise RuntimeError(f"Expected {kind} {fields}, got {event}")


def run(count):
    errors = []
    with contextlib.ExitStack() as stack:
        peers = []
        a, b = socket.socketpair()
        with a, b:
            for sock in (a, b):
                fd = sock.fileno()
                proc = stack.enter_context(subprocess.Popen(
                    [sys.executable, "-c", f"import session;session.session({fd},{fd},True)"],
                    pass_fds=(fd,), stdin=subprocess.PIPE, stdout=subprocess.PIPE))
                stack.callback(proc.kill)
                peers.append(proc)
        left, right = peers
        for proc in peers:
            expect(proc, "ready")
        latency = []
        for i in range(1000):
            start = time.perf_counter_ns()
            left.stdin.write(b'{"text":"ping"}\n')
            left.stdin.flush()
            expect(left, "delivered", id=i+1)
            elapsed = (time.perf_counter_ns() - start) / 1000
            expect(right, "message", id=i+1, text="ping")
            if i >= 100:
                latency.append(elapsed)

        def consume(proc, offset):
            sent = received = 0
            try:
                for _ in range(count*2):
                    obj = json.loads(proc.stdout.readline())
                    if obj["event"] == "delivered":
                        sent += 1
                        expected = dict(event="delivered", id=sent+offset)
                    else:
                        received += 1
                        expected = dict(event="message", id=received+1000-offset,
                                        text=str(received))
                    if obj != expected:
                        raise RuntimeError((obj, expected))
                if sent != count or received != count:
                    raise RuntimeError("Wrong counts")
            except Exception as exc:
                errors.append(exc)
                for p in peers:
                    p.kill()

        def produce(proc):
            for i in range(1, count+1):
                proc.stdin.write(('{"text":"%d"}\n' % i).encode())
            proc.stdin.flush()

        tasks = [(consume, (left, 1000)), (consume, (right, 0)),
                 (produce, (left,)), (produce, (right,))]
        threads = [threading.Thread(target=f, args=args) for f, args in tasks]
        start = time.perf_counter()
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        elapsed = time.perf_counter() - start
        if errors:
            raise errors[0]
        left.stdin.close()
        for proc in peers:
            expect(proc, "closed")
            if proc.wait(5) or proc.stdout.read():
                raise RuntimeError("Unexpected exit or trailing output")
    usage = resource.getrusage(resource.RUSAGE_CHILDREN)
    return dict(confirmed_messages=count*2, seconds=elapsed, msg_s=round(count*2/elapsed),
                ack_us=percentiles(latency), child_cpu_s=usage.ru_utime+usage.ru_stime,
                peak_child_rss_kib=usage.ru_maxrss // (1024 if sys.platform == "darwin" else 1))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--count", type=int, default=5000, help="per direction")
    args = parser.parse_args()
    signal.alarm(180)
    result = dict(socketpair=run(args.count), ssh=None, metadata=metadata(),
                  frames_s={n: parser_rate(n) for n in (1, 512)})
    print(json.dumps(result, indent=2))
