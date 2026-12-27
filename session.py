"""Symmetric line protocol for terminal-chat endpoints."""
import json
import os
from collections import deque
import time

from transport import HIGH, Output, nonblocking, wait

LIMIT = 4096
HELLO = b"terminal-chat/2"
TIMEOUT = 30
WINDOW = 64
# Leave room for receipts while data writes are congested.
ACK_RESERVE = LIMIT * 2


def write(fd, data):
    out = Output(fd, TIMEOUT)
    with nonblocking(fd):
        out.put(data)
        while out.size:
            out.flush()
            if out.size:
                wait([], [out])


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


def render(machine, kind, **fields):
    if machine:
        text = json.dumps(dict(event=kind, **fields))
    elif kind == "message":
        text = "peer> " + "".join(c if c.isprintable() else "�" for c in fields["text"])
    elif kind == "ready":
        text = "Connected. /quit ends chat, /help lists commands."
    elif kind == "closed":
        text = "Disconnected."
    elif kind == "waiting":
        text = "On the other computer run\npython3 chat.py join USER@HOST " + fields["room"]
    else:
        return b""
    return (text + "\n").encode()


def event(machine, kind, **fields):
    write(1, render(machine, kind, **fields))


class InvalidInput(ValueError):
    pass


def payload(line, machine):
    try:
        if not machine:
            line.decode()
            return line
        obj = json.loads(line.decode())
        if not isinstance(obj, dict) or not isinstance(obj.get("text"), str):
            raise InvalidInput('Expected {"text":"..."}')
        data = obj["text"].encode()
        if b"\n" in data or len(data) > LIMIT:
            raise InvalidInput("Expected one line up to 4096 bytes")
        return data
    except InvalidInput:
        raise
    except (ValueError, RecursionError) as exc:
        raise InvalidInput("Invalid UTF-8 or JSON") from exc


def session(reader, writer, machine=False):
    outstanding = deque()
    try:
        with nonblocking(writer, 1):
            run(reader, Output(writer, TIMEOUT), Output(1, TIMEOUT), machine, outstanding)
    except (OSError, ValueError, KeyboardInterrupt) as error:
        error.unconfirmed = len(outstanding)
        raise


def run(reader, wire, display, machine, outstanding):
    queue = deque()
    local, remote = bytearray(), bytearray()
    sent = received = acked = 0
    ready = closing = peer_closed = False
    finished = final_sent = False
    fragment_due = None
    deadline = time.monotonic() + TIMEOUT

    def send(frame):
        wire.put(frame + b"\n")

    transmitted = 0

    def written():
        nonlocal transmitted
        transmitted += 1

    def acknowledge():
        send(b"A")

    send(HELLO)
    while True:
        display.flush()
        if peer_closed and not display.size and not final_sent:
            send(b"F")
            final_sent = True
        wire.flush()
        if finished and final_sent and not wire.size and not display.size:
            if local or any(item is not None for item in queue):
                raise ConnectionError("Peer disconnected with unsent input")
            event(machine, "closed")
            return
        inputs = []
        if not finished and display.size < HIGH and wire.size < HIGH + ACK_RESERVE:
            inputs.append(reader)
        if ready and not closing and len(outstanding) < WINDOW and wire.size < HIGH and display.size < HIGH:
            inputs.append(0)
        buffered = bool(queue and 0 in inputs)
        due = deadline
        if outstanding:
            due = min(due, outstanding[0]) if due else outstanding[0]
        if fragment_due:
            due = min(due, fragment_due) if due else fragment_due
        readable = wait(inputs, (wire, display), due, buffered)
        if reader in readable:
            data = os.read(reader, LIMIT)
            if not data:
                raise ConnectionError(f"Connection lost, {sent - acked} unconfirmed")
            for frame in lines(remote, data, LIMIT + 2):
                if not ready and frame == HELLO:
                    ready = True
                    deadline = None
                    display.put(render(machine, "ready"))
                elif not ready:
                    raise ValueError("Incompatible peer or unexpected SSH output")
                elif frame.startswith(b"M ") and not peer_closed:
                    received += 1
                    display.put(render(machine, "message", id=received, text=frame[2:].decode()),
                                acknowledge)
                elif frame == b"A" and acked < transmitted:
                    acked += 1
                    outstanding.popleft()
                    display.put(render(machine, "delivered", id=acked))
                elif frame == b"Q" and not peer_closed:
                    peer_closed = True
                    if not closing:
                        closing = True
                        send(b"Q")
                        deadline = time.monotonic() + TIMEOUT
                elif frame == b"F" and peer_closed and sent == acked and not finished:
                    finished = True
                else:
                    raise ValueError("Invalid peer frame")
            if not remote:
                fragment_due = None
            elif fragment_due is None or b"\n" in data:
                fragment_due = time.monotonic() + TIMEOUT
        if (0 in readable or buffered) and not closing:
            if not queue:
                data = os.read(0, LIMIT)
                if not data:
                    if local:
                        queue.append(bytes(local))
                        local.clear()
                    queue.append(None)
                else:
                    try:
                        queue.extend(lines(local, data, LIMIT * 6 + 128 if machine else LIMIT))
                    except ValueError as exc:
                        raise InvalidInput("Input line too long") from exc
            while queue and sent - acked < WINDOW and wire.size < HIGH and display.size < HIGH:
                line = queue.popleft()
                if line is None or (not machine and line == b"/quit"):
                    closing = True
                    send(b"Q")
                    deadline = time.monotonic() + TIMEOUT
                    break
                if not machine and line == b"/help":
                    display.put(b"/quit disconnects. // sends a literal slash.\n")
                    continue
                if not machine and line.startswith(b"//"):
                    line = line[1:]
                line = payload(line, machine)
                outstanding.append(time.monotonic() + TIMEOUT)
                wire.put(b"M " + line + b"\n", written)
                sent += 1
