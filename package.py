"""Build from an explicit manifest. No credentials or user data are copied."""
from pathlib import Path
import hashlib
import io
import json
import os
import plistlib
import shutil
import subprocess
import sys
import tarfile
import tempfile
import zipfile

from deploy import FILES

version = Path("VERSION").read_text().strip()
prefix = "terminal-chat-" + version
out = Path("dist")
payload = FILES + ("install.sh", "Terminal-Chat.desktop") + (("release.pub",) if Path("release.pub").is_file() else ())


def archive(entries):
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:xz") as tar:
        directories = {str(parent) for n in entries for parent in Path(n).parents
                       if str(parent) != "."}
        for directory in sorted(directories):
            info = tarfile.TarInfo("./"+directory+"/")
            info.type = tarfile.DIRTYPE
            info.mode = 0o755
            tar.addfile(info)
        for name, (data, mode) in entries.items():
            info = tarfile.TarInfo("./" + name)
            info.mode = mode
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    return buffer.getvalue()


def deb():
    control = f"""Package: terminal-chat
Version: {version.replace('-rc','~rc')}
Architecture: arm64
Maintainer: Terminal Chat <noreply@users.noreply.github.com>
Depends: python3 (>= 3.9), openssh-client
Recommends: python3-tk, openssh-server, qrencode, zbar-tools
Description: Install Terminal Chat for the current user on first launch
"""
    base = "usr/lib/terminal-chat/"
    entries = {base+n: (Path(n).read_bytes(), 0o644) for n in payload}
    entries["usr/bin/termchat"] = (b'''#!/bin/sh
set -eu
if [ -L "$HOME/.local/bin/termchat" ]; then exit 1; fi
if [ ! -x "$HOME/.local/bin/termchat" ]; then
    sh /usr/lib/terminal-chat/install.sh >&2
fi
grep -Fxq '# managed by terminal-chat-v1' "$HOME/.local/bin/termchat" || exit 1
exec "$HOME/.local/bin/termchat" "$@"
''', 0o755)
    entries["usr/share/applications/terminal-chat.desktop"] = (b"""[Desktop Entry]
Name=Terminal Chat
Type=Application
Terminal=true
Exec=/usr/bin/termchat
Icon=utilities-terminal
Categories=Network;Chat;
""", 0o644)
    with (out / (prefix + "_arm64.deb")).open("wb") as f:
        f.write(b"!<arch>\n")
        for name, data in [("debian-binary", b"2.0\n"),
                           ("control.tar.xz", archive({"control": (control.encode(), 0o644)})),
                           ("data.tar.xz", archive(entries))]:
            f.write(f"{name:<16}{0:<12}{0:<6}{0:<6}{100644:<8}{len(data):<10}`\n".encode())
            f.write(data + b"\n" * (len(data) % 2))


def mac():
    script = '''
set root to POSIX path of (path to me)
set target to (POSIX path of (path to home folder)) & "Applications/Terminal Chat.app"
set launcher to (POSIX path of (path to home folder)) & ".local/bin/termchat"
if root is not (target & "/") then
    do shell script "mkdir -p ~/Applications && test ! -L " & quoted form of target & " && if test ! -e " & quoted form of target & "; then ditto " & quoted form of root & " " & quoted form of target & "; else test -f " & quoted form of (target & "/Contents/Resources/client/terminal-chat-app") & "; fi"
end if
set installer to root & "Contents/Resources/client/install.sh"
tell application "Terminal"
    activate
    do script "if test -L " & quoted form of launcher & "; then echo 'Unsafe launcher'; elif test -x " & quoted form of launcher & "; then grep -Fxq '# managed by terminal-chat-v1' " & quoted form of launcher & " && " & quoted form of launcher & "; else sh " & quoted form of installer & " --launch; fi"
end tell
'''
    with tempfile.TemporaryDirectory() as temp:
        folder = Path(temp)
        app = folder / "Terminal Chat.app"
        subprocess.run(["osacompile", "-o", app, "-e", script], check=True)
        info = app/"Contents/Info.plist"
        metadata = plistlib.loads(info.read_bytes())
        metadata.update(CFBundleIdentifier="org.termchat.installer",
                        CFBundleShortVersionString=version.split("-")[0],
                        NSAppleEventsUsageDescription="Open Terminal for the local installer and app.")
        info.write_bytes(plistlib.dumps(metadata))
        client = app / "Contents/Resources/client"
        client.mkdir()
        (client/"terminal-chat-app").write_text("org.termchat.endpoint")
        for name in payload:
            shutil.copy2(name, client)
        identity = os.environ.get("MAC_SIGN_IDENTITY")
        if identity:
            entitlement = folder/"automation.plist"
            entitlement.write_bytes(plistlib.dumps({"com.apple.security.automation.apple-events": True}))
            subprocess.run(["codesign", "--force", "--timestamp", "--options", "runtime",
                            "--entitlements", entitlement, "--sign", identity, app], check=True)
            entitlement.unlink()
            subprocess.run(["codesign", "--verify", "--strict", app], check=True)
        image = out / (prefix + "-arm64.dmg")
        subprocess.run(["hdiutil", "create", "-fs", "HFS+", "-volname", "Terminal Chat",
                        "-srcfolder", folder, image], check=True)
        if identity:
            subprocess.run(["codesign", "--timestamp", "--sign", identity, image], check=True)
            if os.environ.get("NOTARY_PROFILE"):
                subprocess.run(["xcrun", "notarytool", "submit", image, "--keychain-profile",
                                os.environ["NOTARY_PROFILE"], "--wait"], check=True)
                subprocess.run(["xcrun", "stapler", "staple", image], check=True)


def build():
    out.mkdir(exist_ok=True)
    if sys.platform == "darwin" and sys.argv[1:] != ["linux"]:
        mac()
        return
    with zipfile.ZipFile(out / (prefix + "-update.zip"), "w") as z:
        for name in FILES:
            z.write(name)
    with tarfile.open(out / (prefix + "-linux.tar.gz"), "w:gz") as tar:
        for name in payload:
            tar.add(name, arcname=prefix + "/" + name)
    deb()
    sbom = dict(bomFormat="CycloneDX", specVersion="1.5", version=1,
                components=[dict(type="file", name=n, hashes=[dict(
                    alg="SHA-256", content=hashlib.sha256(Path(n).read_bytes()).hexdigest())])
                            for n in payload] + [dict(type="application", name=n) for n in
                            ("Python >=3.9", "OpenSSH", "Tk", "qrencode", "zbar", "Avahi")])
    (out / (prefix + ".cdx.json")).write_text(json.dumps(sbom, indent=2)+"\n")


if __name__ == "__main__":
    build()
