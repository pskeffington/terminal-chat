"""Offline exchange. Discovery is advisory and has no route into the trust store."""
import base64
from contextlib import contextmanager
import fcntl
import hashlib
import json
import os
from pathlib import Path
import pwd
import re
import secrets
import socket
import subprocess
import sys
import tempfile
import time

from deploy import STATE, atomic, private

HOST_KEY = Path("/etc/ssh/ssh_host_ed25519_key.pub")
TTL = 300
DOMAIN = "terminal-chat-pair-v1"


@contextmanager
def locked():
    private(STATE)
    with (STATE / "lock").open("a") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        yield


def load():
    path = STATE / "devices.json"
    return json.loads(path.read_bytes()) if path.exists() else dict(peers={}, pending=None)


def save(db):
    atomic(STATE / "devices.json", json.dumps(db, sort_keys=True).encode())


def fingerprint(key):
    raw = base64.b64decode(key, validate=True)
    if len(raw) != 51 or raw[:19] != b"\0\0\0\x0bssh-ed25519\0\0\0 ":
        raise ValueError("Expected an Ed25519 public key")
    return "SHA256:" + base64.b64encode(hashlib.sha256(raw).digest()).decode().rstrip("=")


def public(path):
    kind, blob, *_ = path.read_text().split()
    if kind != "ssh-ed25519":
        raise ValueError("An Ed25519 host key is required")
    fingerprint(blob)
    return blob


def validate(device):
    if not isinstance(device, dict) or set(device) != {"address", "user", "key", "host"}:
        raise ValueError("Invalid device")
    if not all(isinstance(v, str) for v in device.values()):
        raise ValueError("Invalid device fields")
    if not re.fullmatch(r"[a-zA-Z0-9:][a-zA-Z0-9.:-]{0,252}", device["address"]):
        raise ValueError("Use a hostname or IP address without a port")
    if not re.fullmatch(r"[a-zA-Z_][a-zA-Z0-9_.-]{0,63}", device["user"]):
        raise ValueError("Invalid account")
    fingerprint(device["host"])
    return fingerprint(device["key"])


def local(address=None):
    device = dict(address=address or socket.gethostname(), user=pwd.getpwuid(os.getuid()).pw_name,
                  key=public(STATE / "identity/device.pub"), host=public(HOST_KEY))
    validate(device)
    return device


def describe(device):
    return (f"{device['user']}@{device['address']}\nHost {fingerprint(device['host'])}"
            f"\nDevice {validate(device)}")


def encode(obj):
    return "TC1." + base64.urlsafe_b64encode(json.dumps(obj, separators=(",", ":"),
                                                       sort_keys=True).encode()).decode()


def decode(token):
    if len(token) > 4096 or not token.startswith("TC1."):
        raise ValueError("Invalid pairing card")
    try:
        obj = json.loads(base64.b64decode(token[4:], altchars=b"-_", validate=True).decode())
    except (ValueError, RecursionError) as err:
        raise ValueError("Malformed pairing card") from err
    if not isinstance(obj, dict) or encode(obj) != token:
        raise ValueError("Noncanonical card")
    kind = obj.get("kind")
    fields = {"kind", "until", "nonce", "device"}
    if kind == "reply":
        fields.add("parent")
    elif kind == "receipt":
        fields = {"kind", "signature"}
        if not isinstance(obj.get("signature"), str):
            raise ValueError("Missing signature")
    elif kind != "invite":
        raise ValueError("Unknown pairing card")
    if set(obj) != fields:
        raise ValueError("Invalid pairing fields")
    if kind != "receipt":
        if type(obj["until"]) is not int or not time.time() < obj["until"] <= time.time()+TTL+30:
            raise ValueError("Expired or invalid invitation")
        if not isinstance(obj["nonce"], str) or not re.fullmatch("[a-f0-9]{32}", obj["nonce"]):
            raise ValueError("Invalid pairing nonce")
        validate(obj["device"])
    return obj


def invite(address=None):
    with locked():
        db = load()
        token = encode(dict(kind="invite", nonce=secrets.token_hex(16),
                            until=int(time.time())+TTL, device=local(address)))
        db["pending"] = dict(invite=token)
        save(db)
        return token


def verify_receipt(key, token, signature):
    with tempfile.TemporaryDirectory(dir=STATE) as folder:
        allowed, sig = Path(folder)/"allowed", Path(folder)/"receipt"
        allowed.write_text("device ssh-ed25519 " + key + "\n")
        sig.write_bytes(signature.encode("ascii"))
        subprocess.run(["ssh-keygen", "-Y", "verify", "-n", DOMAIN, "-I", "device",
                        "-f", allowed, "-s", sig], input=token.encode(), check=True,
                       capture_output=True)


def accept(token, approve, address=None):
    obj = decode(token)
    kind = obj["kind"]
    if kind != "receipt":
        peer = obj["device"]
        if not approve(describe(peer)):
            raise ValueError("Approval denied")
    with locked():
        db = load()
        pending = db["pending"] or {}
        obj = decode(token)
        if kind == "receipt":
            if "reply" not in pending:
                raise ValueError("No outstanding response")
            peer = decode(pending["invite"])["device"]
            verify_receipt(peer["key"], pending["reply"], obj["signature"])
        key = validate(peer)
        if key in db["peers"] or peer["key"] == public(STATE/"identity/device.pub"):
            raise ValueError("Duplicate or local identity")
        if kind == "invite":
            reply = encode(dict(kind="reply", nonce=secrets.token_hex(16),
                                device=local(address), until=obj["until"],
                                parent=hashlib.sha256(token.encode()).hexdigest()))
            db["pending"] = dict(invite=token, reply=reply)
            save(db)
            return reply
        result = None
        if kind == "reply":
            if set(pending) != {"invite"}:
                raise ValueError("No unused invitation")
            request = pending["invite"]
            original = decode(request)
            if (obj["parent"] != hashlib.sha256(request.encode()).hexdigest()
                    or obj["until"] != original["until"]):
                raise ValueError("Invitation mismatch")
            signature = subprocess.run(["ssh-keygen", "-Y", "sign", "-n", DOMAIN, "-f",
                                        STATE/"identity/device"], input=token.encode(),
                                       check=True, capture_output=True).stdout.decode()
            result = encode(dict(kind="receipt", signature=signature))
        db["peers"][key] = peer
        db["pending"] = None
        save(db)
        return result


def revoke(key):
    with locked():
        db = load()
        if key not in db["peers"]:
            raise ValueError("Unknown device")
        del db["peers"][key]
        db["pending"] = None
        save(db)


def discover():
    if sys.platform == "darwin":
        cmd = ["dns-sd", "-B", "_ssh._tcp", "local."]
    else:
        cmd = ["avahi-browse", "-rtp", "_ssh._tcp"]
    try:
        data = subprocess.run(cmd, capture_output=True, timeout=4).stdout
    except subprocess.TimeoutExpired as exc:
        data = exc.stdout or b""
    names = []
    for line in data.decode(errors="replace").splitlines()[:100]:
        parts = line.split(";")
        if line.startswith("=") and len(parts) > 6:
            names.append(parts[6])
        elif " Add " in line:
            names.append(line.split()[-1] + ".local")
    return sorted({n for n in names if re.fullmatch(r"[A-Za-z0-9.-]{1,253}", n)})
