"""Symmetric line protocol for terminal-chat endpoints."""
import json
import os
import select
from collections import deque
import time

LIMIT = 4096
HELLO = b"terminal-chat/2"
TIMEOUT = 30


def write(fd, data):
    view = memoryview(data)
    deadline = time.monotonic() + TIMEOUT
    blocking = os.get_blocking(fd)
    os.set_blocking(fd, False)
    try:
        while view:
            remaining = deadline - time.monotonic()
            if remaining <= 0 or not select.select([], [fd], [], remaining)[1]:
                raise TimeoutError("Transport stalled")
            try:
                view = view[os.write(fd, view):]
            except BlockingIOError:
                continue
    finally:
        os.set_blocking(fd, blocking)


def lines(buf, data, limit):
    # rfind indexes the complete prefix. split scans it in C without
    # repeatedly moving the remainder. Only the partial suffix survives.
    end = data.rfind(b"\n")
    if end < 0:
        buf.extend(data)
    else:
        frames = data[:end].split(b"\n")
        if buf:
            frames[0] = bytes(buf) + frames[0]
        buf[:] = data[end + 1:]
        for frame in frames:
            if len(frame) > limit:
                raise ValueError("Line too long")
            yield frame
    if len(buf) > limit:
        raise ValueError("Line too long")


def event(machine, kind, **fields):
    if machine:
        print(json.dumps(dict(event=kind, **fields)), flush=True)
    elif kind == "message":
        safe = "".join(c if c.isprintable() else "�" for c in fields["text"])
        print("peer>", safe, flush=True)
    elif kind == "ready":
        print("Connected. /quit ends chat, /help lists commands.", flush=True)
    elif kind == "closed":
        print("Disconnected.", flush=True)
    elif kind == "waiting":
        print("On the other computer run", flush=True)
        print("python3 chat.py join USER@HOST", fields["room"], flush=True)


def session(reader, writer, machine=False):
    queue = deque()
    local, remote = bytearray(), bytearray()
    sent = received = acked = 0
    ready = closing = peer_closed = False
    deadline = time.monotonic() + TIMEOUT

    def send(frame):
        write(writer, frame + b"\n")

    send(HELLO)
    while True:
        inputs = [reader]
        if ready and not closing and sent - acked < 4:
            inputs.append(0)
        timeout = None if deadline is None else deadline - time.monotonic()
        if timeout is not None and timeout <= 0:
            raise TimeoutError("Peer did not respond")
        buffered = bool(queue and 0 in inputs)
        readable = select.select(inputs, [], [], 0 if buffered else timeout)[0]
        if reader in readable:
            data = os.read(reader, LIMIT)
            if not data:
                raise ConnectionError(f"Connection lost, {sent - acked} unconfirmed")
            for frame in lines(remote, data, LIMIT + 2):
                if not ready and frame == HELLO:
                    ready = True
                    deadline = None
                    event(machine, "ready")
                elif not ready:
                    raise ValueError("Incompatible peer or unexpected SSH output")
                elif frame.startswith(b"M ") and not peer_closed:
                    received += 1
                    event(machine, "message", id=received, text=frame[2:].decode())
                    send(b"A")
                elif frame == b"A" and acked < sent:
                    acked += 1
                    event(machine, "delivered", id=acked)
                    deadline = time.monotonic() + TIMEOUT if closing or sent > acked else None
                elif frame == b"Q" and not peer_closed:
                    peer_closed = True
                    if not closing:
                        closing = True
                        send(b"Q")
                        deadline = time.monotonic() + TIMEOUT
                    send(b"F")
                elif frame == b"F" and peer_closed and sent == acked:
                    if local or any(item is not None for item in queue):
                        raise ConnectionError("Peer disconnected with unsent input")
                    event(machine, "closed")
                    return
                else:
                    raise ValueError("Invalid peer frame")
        if (0 in readable or buffered) and not closing:
            if not queue:
                data = os.read(0, LIMIT)
                if not data:
                    if local:
                        queue.append(bytes(local))
                        local.clear()
                    queue.append(None)
                else:
                    queue.extend(lines(local, data, LIMIT * 6 + 128 if machine else LIMIT))
            while queue and sent - acked < 4:
                line = queue.popleft()
                if line is None or (not machine and line == b"/quit"):
                    closing = True
                    send(b"Q")
                    deadline = time.monotonic() + TIMEOUT
                    break
                if machine:
                    obj = json.loads(line.decode())
                    if not isinstance(obj, dict) or not isinstance(obj.get("text"), str):
                        raise ValueError('Expected {"text":"..."}')
                    line = obj["text"].encode()
                    if b"\n" in line or len(line) > LIMIT:
                        raise ValueError("Expected one line up to 4096 bytes")
                elif line == b"/help":
                    print("/quit disconnects. // sends a literal slash.", flush=True)
                    continue
                elif line.startswith(b"//"):
                    line = line[1:]
                if not machine:
                    line.decode()
                if sent == acked:
                    deadline = time.monotonic() + TIMEOUT
                send(b"M " + line)
                sent += 1
