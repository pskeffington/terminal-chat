"""Bounded output for pipes and Unix streams. Callers own the descriptors."""
from collections import deque
from contextlib import contextmanager
import os
import select
import time

HIGH = 65536


@contextmanager
def nonblocking(*fds):
    changed = []
    try:
        for fd in fds:
            if os.get_blocking(fd):
                os.set_blocking(fd, False)
                changed.append(fd)
        yield
    finally:
        for fd in changed:
            os.set_blocking(fd, True)


class Output:
    def __init__(self, fd, timeout):
        self.fd = fd
        self.timeout = timeout
        self.pending = deque()
        self.size = 0

    def put(self, data, done=None):
        if data:
            self.pending.append((memoryview(data), time.monotonic()+self.timeout, done))
            self.size += len(data)

    def flush(self):
        if not self.pending:
            return
        view, deadline, _ = self.pending[0]
        if time.monotonic() >= deadline:
            raise TimeoutError("Output stalled")
        try:
            if len(self.pending) == 1:
                n = os.write(self.fd, view)
            else:
                # POSIX guarantees at least 16 vectors.
                n = os.writev(self.fd, [self.pending[i][0]
                                        for i in range(min(16, len(self.pending)))])
        except (BlockingIOError, InterruptedError):
            return
        if not n:
            raise BrokenPipeError("Zero-length write")
        self.size -= n
        while n:
            view, deadline, done = self.pending[0]
            if n < len(view):
                self.pending[0] = (view[n:], deadline, done)
                return
            n -= len(view)
            self.pending.popleft()
            if done:
                done()


def wait(inputs, outputs, deadline=None, immediate=False, interval=None):
    writes = []
    for out in outputs:
        if out.pending:
            writes.append(out.fd)
            due = out.pending[0][1]
            deadline = due if deadline is None else min(deadline, due)
    timeout = None if deadline is None else deadline - time.monotonic()
    if timeout is not None and timeout <= 0:
        raise TimeoutError("Peer or output stalled")
    if interval is not None:
        timeout = min(timeout, interval) if timeout is not None else interval
    return select.select(inputs, writes, [], 0 if immediate else timeout)[0]


def pump(fd, timeout, authorized=None):
    routes = {fd: Output(1, timeout), 0: Output(fd, timeout)}
    with nonblocking(fd, 1):
        eof = False
        check_at = 0
        while True:
            if authorized and time.monotonic() >= check_at:
                if not authorized():
                    raise PermissionError("Device no longer authorized")
                check_at = time.monotonic()+1
            for out in routes.values():
                out.flush()
            if eof and not any(out.size for out in routes.values()):
                return
            inputs = [] if eof else [src for src, out in routes.items() if out.size < HIGH]
            for src in wait(inputs, routes.values(), interval=1 if authorized else None):
                data = os.read(src, 8192)
                if not data:
                    eof = True
                    break
                routes[src].put(data)
