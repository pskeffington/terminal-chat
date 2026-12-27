"""One conversation over an existing, trusted SSH account."""
import argparse
import json
import os
import re
import signal
import socket
import stat
import subprocess
import sys
import tempfile

from session import InvalidInput, TIMEOUT, event, session
from transport import nonblocking
from transport import pump


def enter_room(path):
    # Pin the directory while resolving the relative socket name.
    fd = os.open(path, os.O_DIRECTORY | os.O_NOFOLLOW | os.O_RDONLY)
    try:
        info = os.fstat(fd)
        if info.st_uid != os.getuid() or info.st_mode & 0o077:
            raise PermissionError("Room must be private and owned by this account")
        os.fchdir(fd)
    finally:
        os.close(fd)
    info = os.lstat("chat")
    if info.st_uid != os.getuid() or not stat.S_ISSOCK(info.st_mode):
        raise PermissionError("Invalid room socket")


def bridge(fd):
    pump(fd, TIMEOUT)


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def main():
    parser = Parser(description=__doc__)
    parser.add_argument("--json", action="store_true", help="JSON Lines for DOTs")
    modes = parser.add_subparsers(dest="mode", required=True)
    modes.add_parser("host")
    join = modes.add_parser("join")
    join.add_argument("destination")
    for command in (join, modes.add_parser("bridge")):
        command.add_argument("room")
    args = parser.parse_args()
    if args.mode == "host":
        with tempfile.TemporaryDirectory(prefix="termchat-", dir="/tmp") as room:
            with socket.socket(socket.AF_UNIX) as server:
                server.bind(room + "/chat")
                server.listen(1)
                event(args.json, "waiting", room=room)
                conn, _ = server.accept()
                server.close()
                with conn:
                    session(conn.fileno(), conn.fileno(), args.json)
        return
    if not re.fullmatch(r"/tmp/termchat-[a-z0-9_]{8}", args.room):
        parser.error("Invalid room path")
    if args.mode == "bridge":
        with socket.socket(socket.AF_UNIX) as conn:
            enter_room(args.room)
            conn.connect("chat")
            bridge(conn.fileno())
        return
    if not re.fullmatch(r"[a-zA-Z0-9_][a-zA-Z0-9_.@:-]*", args.destination):
        parser.error("Invalid SSH destination")
    command = ["ssh", "-T", "-a", "-x", "-oStrictHostKeyChecking=yes",
               "-oClearAllForwardings=yes", "-oControlPath=none",
               "-oConnectTimeout=12", "-oServerAliveInterval=10",
               "-oServerAliveCountMax=3", "-oEscapeChar=none",
               "-oBatchMode=" + ("yes" if args.json else "no"),
               args.destination, "python3 ~/github/terminal-chat/chat.py bridge", args.room]
    connect(command, args.json)


def connect(command, machine):
    with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as ssh:
        try:
            session(ssh.stdout.fileno(), ssh.stdin.fileno(), machine)
        finally:
            ssh.stdin.close()
            try:
                ssh.wait(timeout=4)
            except subprocess.TimeoutExpired:
                ssh.kill()
                ssh.wait()
        if ssh.returncode:
            raise ConnectionError("SSH process failed")


def interrupted(signum, frame):
    raise KeyboardInterrupt


def cli(action=main):
    signal.signal(signal.SIGTERM, interrupted)
    try:
        action()
        return 0
    except (OSError, ValueError, KeyboardInterrupt) as error:
        if isinstance(error, InvalidInput):
            code, category = 2, "input"
        elif isinstance(error, TimeoutError):
            code, category = 4, "timeout"
        elif isinstance(error, OSError):
            code, category = 5, "transport"
        elif isinstance(error, KeyboardInterrupt):
            code, category = 130, "interrupted"
        else:
            code, category = 3, "protocol"
        count = getattr(error, "unconfirmed", 0)
        if "--json" in sys.argv:
            message = json.dumps(dict(event="error", category=category,
                                      code=code, unconfirmed=count))
        else:
            message = f"{category}: {error} ({count} unconfirmed)"
        try:
            with nonblocking(2):
                os.write(2, (message + "\n").encode())
        except OSError:
            pass
        return code


if __name__ == "__main__":
    sys.exit(cli())
