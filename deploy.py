"""User-owned immutable installs. No SSH configuration changes at install time."""
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import zipfile

SOURCE = Path(__file__).resolve().parent
HOME = Path.home()
ROOT = HOME / ".local/share/terminal-chat"
CURRENT = ROOT / "current"
PREVIOUS = ROOT / "previous"
STATE = HOME / ".config/terminal-chat"
BIN = HOME / ".local/bin/termchat"
DESKTOP = HOME / ".local/share/applications/Terminal-Chat.desktop"
FILES = ("VERSION", "chat.py", "session.py", "transport.py", "deploy.py", "endpoint.py",
         "pairing.py", "access.py", "interface.py", "services.py", "pi_chat.py")
OWNER = "# managed by terminal-chat-v1"


def private(path):
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    st = path.lstat()
    if path.is_symlink() or st.st_uid != os.getuid() or st.st_mode & 0o077:
        raise PermissionError(f"Require a private directory owned by you: {path}")


def atomic(path, data, mode=0o600):
    fd, tmp = tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            os.fchmod(fd, mode)
            f.flush()
            os.fsync(fd)
        os.replace(tmp, path)
    finally:
        Path(tmp).unlink(missing_ok=True)


def link(name, target):
    if name.exists() and not name.is_symlink():
        raise FileExistsError(name)
    with tempfile.TemporaryDirectory(dir=ROOT) as d:
        new = Path(d) / "link"
        new.symlink_to(target)
        os.replace(new, name)


def managed(path):
    if path.is_symlink() or (path.exists() and OWNER not in path.read_text().splitlines()):
        raise FileExistsError(f"Refusing to replace unmanaged path {path}")


def identity():
    private(STATE)
    dest = STATE / "identity"
    if not dest.exists():
        with tempfile.TemporaryDirectory(dir=STATE) as d:
            key = Path(d) / "device"
            subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C",
                            "terminal-chat", "-f", str(key)], check=True)
            os.rename(d, dest)
    private(dest)
    key = dest / "device"
    if key.stat().st_mode & 0o077 or any(
            f.is_symlink() or not f.is_file() or f.stat().st_uid != os.getuid()
            for f in (key, dest / "device.pub")):
        raise PermissionError("Unsafe or incomplete identity. Restore it or explicitly rotate.")


def launchers():
    if not re.fullmatch(r"[/a-zA-Z0-9_.+-]+", str(HOME)):
        raise ValueError("Unsupported home path for secure launcher")
    result = {BIN: ("#!/bin/sh\n" + OWNER + "\nexec " + shlex.quote(sys.executable)
                    + ' -I ' + str(CURRENT / "endpoint.py") + ' "$@"\n')}
    for alias in ("pi-chat", "pi-connector"):
        result[BIN.with_name(alias)] = result[BIN].replace(' "$@"', ' ' + alias + ' "$@"')
    if sys.platform != "darwin":
        result[DESKTOP] = ("[Desktop Entry]\n" + OWNER + "\nName=Terminal Chat\n"
                           f"Type=Application\nExec={BIN}\nTerminal=true\n"
                           "Icon=utilities-terminal\nCategories=Network;Chat;\n")
    return result


def health(path):
    subprocess.run([sys.executable, "-I", str(path / "endpoint.py"), "status"],
                   check=True, timeout=15)


def install(source=SOURCE):
    if sys.version_info < (3, 9) or not all(shutil.which(x) for x in ("ssh", "ssh-keygen")):
        raise RuntimeError("Python 3.9+ and OpenSSH required")
    private(ROOT)
    for launcher in launchers():
        managed(launcher)
    identity()
    if (source/"release.pub").is_file():
        pin = (source/"release.pub").read_text().strip()
        if not re.fullmatch(r"ssh-ed25519 [A-Za-z0-9+/=]+", pin):
            raise ValueError("Invalid release public key")
        installed = STATE/"release.pub"
        if installed.exists() and installed.read_text().strip() != pin:
            raise ValueError("Release signer changed")
        if not installed.exists():
            atomic(installed, (pin+"\n").encode())
    version = (source / "VERSION").read_text().strip()
    if not re.fullmatch(r"\d+\.\d+\.\d+(?:-rc\d+)?", version):
        raise ValueError("Invalid version")
    files = {name: (source / name).read_bytes() for name in FILES}
    digest = hashlib.sha256(b"".join(hashlib.sha256(data).digest()
                                     for data in files.values())).hexdigest()
    target = ROOT / (version + "-" + digest[:16])
    if not target.exists():
        with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
            for name, data in files.items():
                atomic(Path(tmp) / name, data)
            os.rename(tmp, target)
    if target.is_symlink() or any((target / n).is_symlink() or
                                  (target / n).read_bytes() != b for n, b in files.items()):
        raise ValueError("Existing version has been modified")
    if CURRENT.is_symlink() and CURRENT.resolve() != target.resolve() and source == SOURCE:
        raise ValueError("Use a signed update to replace an existing install")
    health(target)
    if CURRENT.exists() and CURRENT.resolve() != target.resolve():
        link(PREVIOUS, CURRENT.resolve())
    link(CURRENT, target)
    for path, content in launchers().items():
        path.parent.mkdir(parents=True, exist_ok=True)
        atomic(path, content.encode(), 0o700)
    print(f"Installed {version} on {platform.system()} {platform.machine()} at {BIN}")


def rollback():
    if not PREVIOUS.is_symlink() or PREVIOUS.resolve().parent != ROOT.resolve():
        raise ValueError("No rollback available")
    old, active = PREVIOUS.resolve(), CURRENT.resolve()
    health(old)
    link(CURRENT, old)
    link(PREVIOUS, active)


def update(archive):
    # Verify the exact bytes that will be installed, even if the file is replaced.
    import io
    bundle = Path(archive)
    if bundle.stat().st_size > 4_000_000:
        raise ValueError("Update too large")
    data = bundle.read_bytes()
    with tempfile.TemporaryDirectory(dir=STATE) as d:
        allowed = Path(d) / "allowed"
        pub = (STATE / "release.pub").read_text().strip()
        if not re.fullmatch(r"ssh-ed25519 [A-Za-z0-9+/=]+", pub):
            raise ValueError("Invalid release trust anchor")
        allowed.write_text("release " + pub + "\n")
        subprocess.run(["ssh-keygen", "-Y", "verify", "-f", str(allowed), "-I", "release",
                        "-n", "terminal-chat-release", "-s", str(bundle)+".sig"],
                       input=data, check=True)
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            if sorted(z.namelist()) != sorted(FILES) or sum(i.file_size for i in z.infolist()) > 4000000:
                raise ValueError("Invalid update contents")
            for name in FILES:
                (Path(d) / name).write_bytes(z.read(name))
        def version(path):
            text = (path/"VERSION").read_text().strip()
            match = re.fullmatch(r"(\d+)\.(\d+)\.(\d+)(?:-rc(\d+))?", text)
            if not match:
                raise ValueError("Malformed version")
            return (*map(int, match.groups()[:3]), match[4] is None, int(match[4] or 0))
        if version(Path(d)) <= version(CURRENT):
            raise ValueError("Update must be newer than the installed release")
        install(Path(d))


def uninstall(purge=False):
    for path in launchers():
        managed(path)
    for path in launchers():
        path.unlink(missing_ok=True)
    for link_path in (CURRENT, PREVIOUS):
        if link_path.is_symlink():
            link_path.unlink()
    for path in ROOT.glob("*"):
        if re.fullmatch(r"\d+\.\d+\.\d+(?:-rc\d+)?-[0-9a-f]{16}", path.name):
            shutil.rmtree(path)
    if purge:
        for name in ("identity", "retired"):
            if (STATE / name).exists():
                shutil.rmtree(STATE / name)
        for name in ("devices.json", "pending.json", "release.pub", "settings.json"):
            (STATE / name).unlink(missing_ok=True)


if __name__ == "__main__":
    if sys.argv[1:] != ["install"]:
        sys.exit("Usage: ./install.sh")
    install()
