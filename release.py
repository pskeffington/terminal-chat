"""Offline artifact inventory and OpenSSH signature gates for release operators."""
import hashlib
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

from package import out, prefix

NAMESPACE = "terminal-chat-release"


def artifacts():
    return [out/(prefix+suffix) for suffix in ("-linux.tar.gz", "_arm64.deb",
            "-update.zip", ".cdx.json", "-arm64.dmg")]


def checksums(items):
    return "".join(f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.name}\n"
                   for p in items).encode()


def verify(item, allowed, principal, domain):
    subprocess.run(["ssh-keygen", "-Y", "verify", "-f", allowed, "-I", principal,
                    "-n", domain, "-s", str(item)+".sig"], input=item.read_bytes(), check=True)


def sign(items, signer, public):
    pin = public.read_text().strip()
    if not re.fullmatch(r"ssh-ed25519 [A-Za-z0-9+/=]+", pin):
        raise ValueError("Provide an independently pinned Ed25519 signer")
    with tempfile.TemporaryDirectory() as tmp:
        allowed = Path(tmp)/"allowed"
        allowed.write_text("release "+pin+"\n")
        for item in items:
            if Path(str(item)+".sig").exists():
                raise FileExistsError("Use a clean output directory")
            subprocess.run(["ssh-keygen", "-Y", "sign", "-n", NAMESPACE, "-f", signer,
                            item], check=True, stdin=subprocess.DEVNULL)
            verify(item, allowed, "release", NAMESPACE)


def authorize():
    dossier = Path(os.environ["TC_DOSSIER"])
    verify(dossier, os.environ["TC_APPROVERS"], "release-controller", "terminal-chat-approval")
    expected = (f"{prefix}\n{os.environ['GITHUB_SHA']}\n{os.environ['TC_CI_RUN']}\n"
                "physical-linux-macos-pi PASS\nsecurity-review PASS\napprove-public-rc\n")
    if dossier.read_bytes() != expected.encode():
        raise ValueError("Approval does not match this release")


if __name__ == "__main__":
    if sys.argv[1:] == ["authorize"]:
        authorize()
    elif sys.argv[1:] == ["sign"]:
        authorize()
        items = artifacts()
        if set(out.iterdir()) != set(items):
            raise ValueError("Missing artifacts or unexpected files")
        sums = out/"SHA256SUMS"
        sums.write_bytes(checksums(items))
        sign(items+[sums], os.environ["TC_SIGNER"], Path("release.pub"))
    else:
        sys.exit("Use authorize or sign")
