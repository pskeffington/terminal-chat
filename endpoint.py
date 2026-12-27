"""Installed endpoint entry point."""
import os
from pathlib import Path
import shutil
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import deploy
import chat
import pairing
import access
import services
import subprocess


def status():
    print("Terminal Chat", (deploy.SOURCE / "VERSION").read_text().strip())
    print("Client:", shutil.which("ssh") or "missing")
    print("Server:", shutil.which("sshd") or "check system SSH service")
    print("Identity:", "ready" if (deploy.STATE / "identity/device.pub").exists() else "missing")
    print("Restricted service:", "configured" if access.service() else "setup required")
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
    access.synchronize()
    if token:
        print(token)
        if sys.stdout.isatty() and shutil.which("qrencode"):
            subprocess.run(["qrencode", "-t", "ANSIUTF8"], input=token.encode())
    else:
        print("Paired")


def main():
    args = sys.argv[1:]
    if args in (["--help"], ["-h"]):
        print("""termchat                      Join Pi-Chat in this terminal
pi-chat [--json] | pi-connector | termchat desktop
termchat install | setup | status | doctor | devices
termchat [--json] host | join [DEVICE_FINGERPRINT]
termchat pair [invite|CARD] [LOCAL_ADDRESS] | pair discover
termchat revoke DEVICE_FINGERPRINT | rotate --confirm
termchat service login | service headless /path/to/DOT | service off
termchat update ZIP | update --rollback
termchat uninstall [--purge-credentials]""")
        return
    if not args or args[0] in ("pi-chat", "pi-connector"):
        import pi_chat
        return pi_chat.main(args or ["pi-chat"])
    if args == ["desktop"]:
        import interface
        return interface.launch()
    if args[0] == "service" and len(args) in (2, 3):
        return services.configure(*args[1:])
    if args[0] == "run-dot" and len(args) == 2:
        return services.run_dot(args[1])
    if len(args) == 2 and args[0] == "gate":
        access.gate(args[1])
        return
    machine = args[:1] == ["--json"]
    mode = args[1:] if machine else args
    if mode == ["host"]:
        return chat.cli(lambda: access.host(machine))
    if len(mode) in (1, 2) and mode[0] == "join":
        def connect():
            peers = pairing.load()["peers"]
            if len(mode) == 1 and len(peers) != 1:
                raise chat.InvalidInput("Specify one device fingerprint")
            access.join(mode[1] if len(mode) > 1 else next(iter(peers)), machine)
        return chat.cli(connect)
    if args == ["install"]:
        deploy.install()
    elif args == ["setup"]:
        access.setup()
        status()
    elif args == ["rotate", "--confirm"]:
        access.rotate()
    elif args in (["status"], ["doctor"]):
        status()
        if args == ["doctor"]:
            print("System SSH active:", services.available())
            print("Startup service:", services.unit().exists())
            print("Verified update key:", (deploy.STATE/"release.pub").is_file())
    elif args and args[0] == "pair":
        pair(args[1:])
    elif args == ["devices"]:
        for peer in pairing.load()["peers"].values():
            print(pairing.describe(peer))
    elif len(args) == 2 and args[0] == "revoke":
        pairing.revoke(args[1])
        access.synchronize()
    elif args == ["update", "--rollback"]:
        deploy.rollback()
    elif len(args) == 2 and args[0] == "update":
        deploy.update(args[1])
    elif args in (["uninstall"], ["uninstall", "--purge-credentials"]):
        services.configure("off")
        access.disable()
        deploy.uninstall(len(args) == 2)
    else:
        raise ValueError("Invalid endpoint command. See termchat --help.")


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, OSError, subprocess.SubprocessError, RuntimeError) as error:
        sys.exit(str(error))
