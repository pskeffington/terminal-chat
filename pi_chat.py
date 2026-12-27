"""Single-room Pi connector and terminal client over the paired SSH gate."""
import asyncio
from collections import deque
import curses
import fcntl
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import tempfile
import time
import textwrap

import access
import deploy
import pairing

HOST = "pi-connector.local"
ROOM = deploy.STATE / "pi.sock"


class Room:
    def __init__(self):
        self.members = {}
        self.epoch = secrets.token_hex(8)
        self.sequence = 0

    def publish(self, event, sender, **fields):
        self.sequence += 1
        data = dict(event=event, room="#lan", sender=sender,
                    id=f"{self.epoch}-{self.sequence}", **fields)
        if event != "message":
            data["members"] = list(self.members)
        frame = (json.dumps(data) + "\n").encode()
        for name, writer in list(self.members.items()):
            if writer.transport.get_write_buffer_size() > 262144:
                writer.transport.abort()
            elif event != "message" or name != sender:
                writer.write(frame)

    async def handle(self, reader, writer):
        name = None
        try:
            key = (await asyncio.wait_for(reader.readline(), 5)).decode().strip()
            peer = pairing.load()["peers"].get(key)
            if not peer or pairing.validate(peer) != key or len(self.members) >= 64:
                return
            # The forced SSH command supplies the fingerprint, never the client.
            name = peer["user"] + "@" + key[7:17] + "-" + secrets.token_hex(3)
            self.members[name] = writer
            self.publish("join", name)
            writer.write((json.dumps(dict(event="ready", sender=name, room="#lan",
                                          members=list(self.members))) + "\n").encode())
            while True:
                line = await reader.readline()
                if not line or not line.endswith(b"\n"):
                    break
                obj = json.loads(line.decode())
                msg = obj.get("text") if isinstance(obj, dict) else None
                if not isinstance(msg, str) or len(msg.encode()) > 4096 or any(
                        not c.isprintable() for c in msg):
                    break
                self.publish("message", name, text=msg)
                await asyncio.sleep(.05)
        except (ValueError, RecursionError, OSError, asyncio.TimeoutError):
            pass
        finally:
            if name and self.members.get(name) is writer:
                del self.members[name]
                self.publish("leave", name)
            writer.close()


async def serve():
    if not access.service():
        raise ValueError("Run termchat setup on the Pi first")
    with (deploy.STATE / "pi.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if ROOM.is_socket():
            ROOM.unlink()
        server = await asyncio.start_unix_server(Room().handle, str(ROOM), limit=24704)
        try:
            async with server:
                print("Pi-Chat #lan ready", flush=True)
                await server.serve_forever()
        finally:
            ROOM.unlink(missing_ok=True)


def connector():
    peers = [(key, p) for key, p in pairing.load()["peers"].items()
             if p["address"].lower().rstrip(".") == HOST]
    if len(peers) != 1:
        raise ValueError("Pair exactly one pi-connector.local using termchat pair")
    key, peer = peers[0]
    if pairing.validate(peer) != key:
        raise ValueError("Invalid connector pin")
    # Resolve the fixed LAN service name via OS mDNS. SSH verifies the pin.
    addresses = socket.getaddrinfo(HOST, 22, type=socket.SOCK_STREAM)
    if not addresses:
        raise ValueError("Cannot resolve pi-connector.local")
    return peer


def screen(win, proc):
    win.timeout(50)
    nav = False
    offset = 0
    accent = curses.A_BOLD
    if curses.has_colors():
        curses.init_pair(1, curses.COLOR_GREEN, curses.COLOR_BLACK)
        accent |= curses.color_pair(1)
    lines = deque(maxlen=500)
    draft = ""
    roster = []
    status = "connecting"
    pending = bytearray()
    incoming = bytearray()
    for pipe in (proc.stdout, proc.stdin):
        os.set_blocking(pipe.fileno(), False)
    while True:
        try:
            chunk = os.read(proc.stdout.fileno(), 8192)
        except BlockingIOError:
            chunk = None
        if chunk == b"":
            raise ValueError("Pi disconnected. Check pairing and connector status.")
        if chunk:
            incoming.extend(chunk)
            while b"\n" in incoming:
                raw, _, incoming = incoming.partition(b"\n")
                obj = json.loads(raw)
                if "members" in obj:
                    roster = obj["members"]
                if obj["event"] == "ready":
                    status = obj["sender"]
                else:
                    lines.append(time.strftime("%H:%M ") + obj["sender"] + " " + obj.get("text", obj["event"]))
            if len(incoming) > 65536:
                raise ValueError("Oversized connector frame")
        if pending:
            try:
                del pending[:os.write(proc.stdin.fileno(), pending)]
            except BlockingIOError:
                pass
        height, width = win.getmaxyx()
        win.erase()
        left, right = (15, 25) if width >= 90 else (0, 0)

        def put(row, col, size, text, style=0):
            try:
                safe = "".join(c if c.isprintable() else "?" for c in text)
                win.addnstr(row, col, safe, max(1, size), style)
            except curses.error:
                pass

        online = status != "connecting"
        label = "SSH CONNECTED" if online else "Connecting"
        put(0, 0, width-1, f" Pi-Chat | {label} | {len(roster)} online | /who /quit", accent)
        if left:
            for y in range(1, height-2):
                put(y, left-1, 1, "|")
                put(y, width-right, 1, "|")
            put(1, 0, left-1, " CHANNELS")
            put(2, 0, left-1, " > #lan", curses.A_REVERSE if nav else accent)
            put(1, width-right+1, right-2, " ONLINE")
            for i, name in enumerate(roster[:max(0, height-5)]):
                put(i+2, width-right+1, right-2, " " + name)
        else:
            nav = False
        span = max(1, width-left-right-2)
        put(1, left, span, "#lan | " + status, curses.A_BOLD)
        rows = max(1, height-5)
        visible = []
        for entry in reversed(lines):
            visible.extend(reversed(textwrap.wrap(entry, span, replace_whitespace=False)))
            if len(visible) >= rows + offset:
                break
        offset = min(offset, max(0, len(visible)-rows))
        for row, line in enumerate(reversed(visible[offset:offset+rows]), 2):
            put(row, left, span, line)
        put(height-2, 0, width-1, "PgUp/PgDn scroll | Tab focus | Enter send" +
            (f" | {offset} lines back" if offset else ""), curses.A_DIM)
        put(height-1, 0, width-1, "> " + draft[-max(1, width-4):])
        win.refresh()
        try:
            ch = win.get_wch()
        except curses.error:
            continue
        if ch == curses.KEY_PPAGE:
            offset += rows
        elif ch == curses.KEY_NPAGE:
            offset = max(0, offset-rows)
        elif ch == "\t":
            nav = not nav
        elif nav:
            if ch in ("\n", "\r", curses.KEY_ENTER):
                nav = False
                offset = 0
        elif ch in ("\n", "\r", curses.KEY_ENTER):
            if draft == "/quit":
                return
            if draft == "/who":
                lines.extend(roster)
            elif draft:
                if status == "connecting" or len(pending) > 65536:
                    lines.append("Waiting for connector. Retry Enter.")
                    continue
                pending.extend((json.dumps(dict(text=draft)) + "\n").encode())
                lines.append(time.strftime("%H:%M ") + "me " + draft)
            draft = ""
        elif ch in ("\x7f", "\b", curses.KEY_BACKSPACE):
            draft = draft[:-1]
        elif isinstance(ch, str) and ch.isprintable() and len((draft+ch).encode()) <= 4096:
            draft += ch


def main(args):
    try:
        if args == ["pi-connector"]:
            return asyncio.run(serve())
        if args not in (["pi-chat"], ["pi-chat", "--json"]):
            raise ValueError("Usage: pi-chat [--json] or pi-connector")
        if len(args) == 1 and not (sys.stdin.isatty() and sys.stdout.isatty()):
            raise ValueError("Run pi-chat in a terminal or use pi-chat --json")
        peer = connector()
        with tempfile.TemporaryDirectory(dir=deploy.STATE) as folder:
            hosts = Path(folder) / "hosts"
            deploy.atomic(hosts, ("termchat-pinned ssh-ed25519 "+peer["host"]+"\n").encode())
            cmd = access.command(peer, hosts)[:-1] + ["pi-chat-v1"]
            if len(args) == 2:
                return subprocess.call(cmd)
            with subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=subprocess.DEVNULL) as proc:
                try:
                    curses.wrapper(screen, proc)
                finally:
                    proc.terminate()
                    try:
                        proc.wait(timeout=3)
                    except subprocess.TimeoutExpired:
                        proc.kill()
    except KeyboardInterrupt:
        return 130
