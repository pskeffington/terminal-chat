"""Installed endpoint entry point."""
import os
from pathlib import Path
import shutil
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import deploy
import chat


def status():
    print("Terminal Chat", (deploy.SOURCE / "VERSION").read_text().strip())
    print("Client:", shutil.which("ssh") or "missing")
    print("Server:", shutil.which("sshd") or "check system SSH service")
    print("Identity:", "ready" if (deploy.STATE / "identity/device.pub").exists() else "missing")
    print("Pairing required for restricted mode")


def main():
    args = sys.argv[1:]
    if args == ["install"]:
        deploy.install()
    elif args in (["status"], ["doctor"], ["setup"]):
        status()
    elif args == ["update", "--rollback"]:
        deploy.rollback()
    elif len(args) == 2 and args[0] == "update":
        deploy.update(args[1])
    elif args in (["uninstall"], ["uninstall", "--purge-credentials"]):
        deploy.uninstall(len(args) == 2)
    else:
        return chat.cli()


if __name__ == "__main__":
    sys.exit(main())
