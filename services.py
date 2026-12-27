"""Opt-in user-session services. No system SSH policy changes."""
import hashlib
import os
from pathlib import Path
import plistlib
import re
import signal
import socket
import subprocess
import sys

from deploy import BIN, HOME, STATE, atomic

LABEL = "org.termchat.endpoint"


def unit():
    if sys.platform == "darwin":
        return HOME / "Library/LaunchAgents" / (LABEL+".plist")
    return HOME / ".config/systemd/user" / (LABEL+".service")


def validate(handler):
    if handler:
        path = Path(handler)
        if (not re.fullmatch(r"/[a-zA-Z0-9_./+-]+", handler) or not path.is_file()
                or path.stat().st_uid not in (os.getuid(), 0)
                or path.stat().st_mode & 0o022 or not os.access(path, os.X_OK)):
            raise PermissionError("Use an absolute path to an owned, trusted executable")
        for node in (path, *path.parents):
            info = node.lstat()
            if node.is_symlink() or info.st_uid not in (os.getuid(), 0) or info.st_mode & 0o022:
                raise PermissionError(f"Unsafe handler path component: {node}")


def definition(handler=None):
    validate(handler)
    command = [str(BIN)] + (["run-dot", handler] if handler else ["desktop"])
    if sys.platform == "darwin":
        return plistlib.dumps(dict(Label=LABEL, ProgramArguments=command, RunAtLoad=True,
                                   KeepAlive=bool(handler), ThrottleInterval=10,
                                   StandardOutPath="/dev/null", StandardErrorPath="/dev/null"))
    target = "default.target" if handler else "graphical-session.target"
    restart = "always" if handler else "no"
    return f"""[Unit]
Description=Terminal Chat user endpoint
After=default.target
[Service]
ExecStart={' '.join(command)}
Restart={restart}
RestartSec=10
KillMode=mixed
StandardOutput=null
StandardError=null
UMask=0077
[Install]
WantedBy={target}
""".replace("After=default.target\n", "" if handler else "After=graphical-session-pre.target\n").encode()


def manager(*args, check=True):
    return subprocess.run(args, check=check, timeout=25, capture_output=True)


def configure(mode, handler=None):
    if mode not in ("off", "login", "headless") or (mode == "headless") != bool(handler):
        raise ValueError("Use service login, service off or service headless /path/to/DOT")
    path = unit()
    stamp = STATE/"unit.sha256"
    if path.is_symlink() or (path.exists() and (not stamp.exists() or
            hashlib.sha256(path.read_bytes()).hexdigest() != stamp.read_text())):
        raise FileExistsError("Unmanaged service")
    data = definition(handler) if mode != "off" else None
    domain = "gui/" + str(os.getuid())
    if path.exists():
        if sys.platform == "darwin":
            if not manager("launchctl", "print", domain+"/"+LABEL, check=False).returncode:
                manager("launchctl", "bootout", domain+"/"+LABEL)
        else:
            manager("systemctl", "--user", "disable", "--now", path.name)
        path.unlink()
        stamp.unlink(missing_ok=True)
    if data:
        path.parent.mkdir(parents=True, exist_ok=True)
        atomic(stamp, hashlib.sha256(data).hexdigest().encode())
        atomic(path, data)
    if sys.platform == "darwin":
        if data:
            manager("launchctl", "bootstrap", domain, str(path))
    elif data:
        manager("systemctl", "--user", "daemon-reload")
        manager("systemctl", "--user", "enable", *(["--now"] if handler else ["desktop"]), path.name)


def stop(child):
    if child.poll() is None:
        child.terminate()
        try:
            child.wait(6)
        except subprocess.TimeoutExpired:
            child.kill()
            child.wait()


def run_dot(handler):
    validate(handler)
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(130))
    app, dot = socket.socketpair()
    with app, dot, subprocess.Popen([handler], stdin=dot, stdout=dot,
                                     stderr=subprocess.DEVNULL) as worker:
        dot.close()
        try:
            with subprocess.Popen([BIN, "--json", "host"], stdin=app, stdout=app) as host:
                app.close()
                try:
                    while worker.poll() is None:
                        try:
                            return host.wait(.5)
                        except subprocess.TimeoutExpired:
                            continue
                    return 5
                finally:
                    stop(host)
        finally:
            stop(worker)


def available():
    if sys.platform == "darwin":
        return manager("launchctl", "print", "system/com.openssh.sshd", check=False).returncode == 0
    return manager("systemctl", "is-active", "ssh.service", "sshd.service",
                   "ssh.socket", check=False).returncode == 0


def start_ssh():
    unit_name = "ssh.service" if Path("/etc/debian_version").exists() else "sshd.service"
    manager("pkexec", "/usr/bin/systemctl", "start", unit_name)
