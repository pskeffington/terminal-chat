"""One conversation over an existing, trusted SSH account."""
import argparse
import os
import re
import select
import socket
import stat
import subprocess
import sys
import tempfile

from session import event, session, write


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
    while True:
        for source in select.select([fd, 0], [], [])[0]:
            data = os.read(source, 8192)
            if not data:
                return
            write(1 if source == fd else fd, data)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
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
    with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as ssh:
        try:
            session(ssh.stdout.fileno(), ssh.stdin.fileno(), args.json)
        finally:
            ssh.stdin.close()
            try:
                ssh.wait(timeout=4)
            except subprocess.TimeoutExpired:
                ssh.kill()
                ssh.wait()
        raise SystemExit(ssh.returncode)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(130)
    except (OSError, ValueError) as error:
        sys.exit(str(error))
