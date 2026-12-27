"""Restricted OpenSSH transport for paired endpoints."""
import json
import os
from pathlib import Path
import pwd
import re
import hashlib
import fcntl
import stat
import socket
import subprocess
import sys
import tempfile

import chat
import deploy
import pairing
from deploy import HOME, STATE, atomic
from session import session, write

MARK = "# Terminal Chat managed keys v1"
PATHS = (".ssh/authorized_keys2", ".ssh/authorized_keys")
COMMAND = "terminal-chat-v2"
SERVICE = STATE / "service.json"
ROOM = STATE / "room"


def check_config(path, seen):
    if path in seen:
        return
    seen.add(path)
    for line in Path(path).read_text().splitlines():
        words = line.split("#", 1)[0].replace("=", " ").split()
        if not words:
            continue
        if words[0].lower() == "match":
            raise ValueError("Conditional sshd policies need administrator review")
        if words[0].lower() == "include":
            for pattern in words[1:]:
                if not re.fullmatch(r"(?:/etc/ssh/)?sshd_config[.]d/[*][.]conf", pattern):
                    raise ValueError("Unsupported sshd include")
                folder = Path("/etc/ssh/sshd_config.d")
                if folder.exists():
                    for child in folder.iterdir():
                        if child.suffix == ".conf":
                            check_config(child, seen)


def inspect_server():
    check_config(Path("/etc/ssh/sshd_config"), set())
    user = pwd.getpwuid(os.getuid()).pw_name
    server = next((p for p in ("/usr/sbin/sshd", "/usr/bin/sshd") if Path(p).is_file()), None)
    if not server or not pairing.HOST_KEY.is_file():
        raise ValueError("Enable system OpenSSH and an Ed25519 host key before setup")
    if not re.fullmatch(r"[A-Za-z0-9_.-]+", user):
        raise ValueError("Unsupported account")
    cmd = [server, "-T", "-C", f"user={user},host=localhost,addr=127.0.0.1"]
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=10)
    if result.returncode:
        if sys.platform == "darwin":
            script = 'do shell script "' + " ".join(cmd) + '" with administrator privileges'
            cmd = ["/usr/bin/osascript", "-e", script]
        else:
            cmd = (["/usr/bin/sudo"] if sys.stdin.isatty() else ["/usr/bin/pkexec"]) + cmd
        result = subprocess.run(cmd, stdout=subprocess.PIPE, text=True, check=True, timeout=90)
    return result.stdout


def server_path(config):
    options = {}
    for line in config.splitlines():
        name, _, value = line.partition(" ")
        options.setdefault(name.lower(), []).append(value.strip())
    def has(key, value):
        return options.get(key) == [value]
    if not (has("pubkeyauthentication", "yes") and has("strictmodes", "yes")
            and has("forcecommand", "none") and has("permituserenvironment", "no")
            and has("authorizedkeyscommand", "none") and has("permittunnel", "no")
            and options.get("authenticationmethods") in (["any"], ["publickey"])
            and "22" in options.get("port", [])
            and str(pairing.HOST_KEY.with_suffix("")) in options.get("hostkey", [])):
        raise ValueError("OpenSSH configuration cannot be validated for restricted keys")
    if any(item not in ("LANG", "LC_*", "COLORTERM", "TERM")
           and not item.startswith("LC_") for row in options.get("acceptenv", [])
           for item in row.split()):
        raise ValueError("Unsupported SSH environment forwarding")
    available = options.get("authorizedkeysfile", [""])[0].split()
    for name in PATHS:
        path = HOME / name
        if name not in available or path.is_symlink():
            continue
        if not path.exists() or owned(path):
            return path
    raise PermissionError("No separate SSH authorization file available. Existing files left intact.")


def owned(path):
    if path.is_symlink() or not path.is_file() or path.stat().st_uid != os.getuid():
        return False
    with path.open("rb") as f:
        return f.readline(100) == (MARK+"\n").encode()


def service():
    if not SERVICE.exists():
        return None
    obj = json.loads(SERVICE.read_bytes())
    if obj["file"] not in PATHS:
        raise ValueError("Invalid authorization path")
    return HOME / obj["file"]


def record(peer):
    key = pairing.validate(peer)
    executable = sys.executable
    script = str(deploy.CURRENT / "endpoint.py")
    if not all(re.fullmatch(r"[/a-zA-Z0-9_.@+-]+", p) for p in (executable, script)):
        raise ValueError("Unsafe forced-command path")
    command = f"{executable} -I {script} gate {key}"
    return f'restrict,command="{command}" ssh-ed25519 {peer["key"]} terminal-chat'


def synchronize():
    with pairing.locked():
        path = service()
        if not path:
            return
        settings = json.loads(SERVICE.read_bytes())
        private_ssh(path.parent)
        data = (MARK+"\n"+"".join(record(d)+"\n" for d in pairing.load()["peers"].values())).encode()
        if path.is_symlink() or not owned(path):
            raise PermissionError("Authorization file changed")
        if hashlib.sha256(path.read_bytes()).hexdigest() not in (settings["digest"], settings.get("next")):
            raise PermissionError("Refusing to overwrite externally modified authorizations")
        settings["digest"] = hashlib.sha256(path.read_bytes()).hexdigest()
        settings["next"] = hashlib.sha256(data).hexdigest()
        atomic(SERVICE, json.dumps(settings).encode())
        atomic(path, data)
        settings["digest"] = settings.pop("next")
        atomic(SERVICE, json.dumps(settings).encode())


def private_ssh(path):
    path.mkdir(mode=0o700, exist_ok=True)
    if path.is_symlink() or path.stat().st_uid != os.getuid() or path.stat().st_mode & 0o022:
        raise PermissionError("Unsafe SSH directory")


def setup():
    path = server_path(inspect_server())
    private_ssh(path.parent)
    with pairing.locked():
        if not service():
            data = (MARK+"\n").encode()
            with path.open("xb") as f:
                os.fchmod(f.fileno(), 0o600)
                f.write(data)
            obj = dict(file=str(path.relative_to(HOME)), digest=hashlib.sha256(data).hexdigest())
            atomic(SERVICE, json.dumps(obj).encode())
        elif service() != path:
            raise ValueError("SSH authorization path changed")
    synchronize()


def disable():
    with pairing.locked():
        path = service()
        if not path:
            return
        settings = json.loads(SERVICE.read_bytes())
        if not owned(path) or hashlib.sha256(path.read_bytes()).hexdigest() not in (settings["digest"], settings.get("next")):
            raise PermissionError("Authorization file changed. Inspect before uninstall.")
        SERVICE.unlink()
        path.unlink()


def gate(key):
    deploy.private(STATE)
    request = os.environ.get("SSH_ORIGINAL_COMMAND")
    if request not in (COMMAND, "pi-chat-v1") or os.environ.get("SSH_TTY"):
        raise PermissionError("Only the restricted chat bridge is permitted")
    if not service() or key not in pairing.load()["peers"]:
        raise PermissionError("Unknown or revoked device")
    with socket.socket(socket.AF_UNIX) as sock:
        sock.settimeout(5)
        sock.connect(str(STATE / "pi.sock" if request == "pi-chat-v1" else ROOM))
        sock.setblocking(True)
        write(sock.fileno(), key.encode()+b"\n")
        chat.pump(sock.fileno(), chat.TIMEOUT,
                  lambda: service() and key in pairing.load()["peers"])


def host(machine=False):
    if not service():
        raise ValueError("Run setup first")
    deploy.private(STATE)
    with (STATE/"host.lock").open("a") as lock, socket.socket(socket.AF_UNIX) as server:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if ROOM.exists() and stat.S_ISSOCK(ROOM.lstat().st_mode) and ROOM.lstat().st_uid == os.getuid():
            ROOM.unlink()
        try:
            server.bind(str(ROOM))
            server.listen(1)
            chat.event(machine, "waiting", room="paired")
            while True:
                conn, _ = server.accept()
                with conn:
                    conn.settimeout(5)
                    try:
                        with conn.makefile("rb", buffering=0) as stream:
                            key = stream.readline(100).decode("ascii").rstrip("\n")
                    except (OSError, UnicodeError):
                        continue
                    if key not in pairing.load()["peers"]:
                        continue
                    conn.setblocking(True)
                    if machine and os.environ.get("TERMCHAT_UI") == "1":
                        chat.event(True, "authenticated", device=key)
                    if not machine:
                        print("Authenticated", key, flush=True)
                    session(conn.fileno(), conn.fileno(), machine)
                    return
        finally:
            if ROOM.exists() and stat.S_ISSOCK(ROOM.lstat().st_mode) and ROOM.lstat().st_uid == os.getuid():
                ROOM.unlink()


def command(peer, hosts):
    pairing.validate(peer)
    return ["ssh", "-F", "/dev/null", "-T", "-a", "-x", "-i", str(STATE/"identity/device"),
            "-oIdentityAgent=none", "-oIdentitiesOnly=yes", "-oBatchMode=yes",
            "-oPasswordAuthentication=no", "-oKbdInteractiveAuthentication=no",
            "-oPreferredAuthentications=publickey", "-oStrictHostKeyChecking=yes",
            "-oHostKeyAlgorithms=ssh-ed25519", "-oHostKeyAlias=termchat-pinned",
            "-oGlobalKnownHostsFile=/dev/null", "-oUserKnownHostsFile="+str(hosts),
            "-oClearAllForwardings=yes", "-oControlPath=none", "-oEscapeChar=none",
            "-oConnectTimeout=8", "-oServerAliveInterval=10", "-oServerAliveCountMax=3",
            "-l", peer["user"], peer["address"], COMMAND]


def join(key, machine=False):
    peer = pairing.load()["peers"].get(key)
    if not peer or pairing.validate(peer) != key:
        raise PermissionError("Unknown or revoked device")
    with tempfile.TemporaryDirectory(dir=STATE) as folder:
        hosts = Path(folder)/"hosts"
        atomic(hosts, ("termchat-pinned ssh-ed25519 "+peer["host"]+"\n").encode())
        chat.connect(command(peer, hosts), machine)


def rotate():
    with pairing.locked():
        previous = STATE / "retired"
        deploy.private(previous)
        import secrets
        archive = previous / secrets.token_hex(16)
        (STATE / "identity").rename(archive)
        try:
            deploy.identity()
        except Exception:
            if not (STATE / "identity").exists():
                archive.rename(STATE / "identity")
            raise
        pairing.save(dict(peers={}, pending=None))
    synchronize()
