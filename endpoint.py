"""Installed endpoint entry point."""
import os
from pathlib import Path
import shutil
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import deploy
import chat
import pairing
import subprocess


def status():
    print("Terminal Chat", (deploy.SOURCE / "VERSION").read_text().strip())
    print("Client:", shutil.which("ssh") or "missing")
    print("Server:", shutil.which("sshd") or "check system SSH service")
    print("Identity:", "ready" if (deploy.STATE / "identity/device.pub").exists() else "missing")
    print("Trusted devices:", len(pairing.load()["peers"]))
    if pairing.HOST_KEY.exists():
        print(pairing.describe(pairing.local()))


def approve(description):
    print(description)
    return input("Compare BOTH fingerprints on the other device. Type approve to trust: ") == "approve"


def pair(args):
    address = args[1] if len(args) > 1 else None
    if args == ["discover"]:
        print(*pairing.discover(), sep="\n")
        return
    token = (pairing.invite(address) if not args or args[0] == "invite"
             else pairing.accept(args[0], approve, address))
    if token:
        print(token)
        if sys.stdout.isatty() and shutil.which("qrencode"):
            subprocess.run(["qrencode", "-t", "ANSIUTF8"], input=token.encode())
    else:
        print("Paired")


def main():
    args = sys.argv[1:]
    if args == ["install"]:
        deploy.install()
    elif args in (["status"], ["doctor"], ["setup"]):
        status()
    elif args and args[0] == "pair":
        pair(args[1:])
    elif args == ["devices"]:
        for peer in pairing.load()["peers"].values():
            print(pairing.describe(peer))
    elif len(args) == 2 and args[0] == "revoke":
        pairing.revoke(args[1])
    elif args == ["update", "--rollback"]:
        deploy.rollback()
    elif len(args) == 2 and args[0] == "update":
        deploy.update(args[1])
    elif args in (["uninstall"], ["uninstall", "--purge-credentials"]):
        deploy.uninstall(len(args) == 2)
    else:
        return chat.cli()


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, OSError, subprocess.SubprocessError, RuntimeError) as error:
        sys.exit(str(error))
