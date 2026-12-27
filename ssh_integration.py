"""CI only. Real OpenSSH in inetd mode over pipes, no listening TCP socket."""
import json
import os
from pathlib import Path
import pwd
import select
import subprocess
import sys
import tempfile
from unittest.mock import patch

import access
import deploy
import pairing


def run(*args, **kw):
    return subprocess.run(args, check=True, timeout=20, **kw)


def exercise(folder):
    env = dict(os.environ, HOME=str(folder))
    run(sys.executable, "-I", "deploy.py", "install", env=env)
    state = folder/".config/terminal-chat"
    key = state/"identity/device"
    host = folder/"server"
    for name in (host, folder/"stranger"):
        run("ssh-keygen", "-t", "ed25519", "-N", "", "-q", "-f", name)
    user = pwd.getpwuid(os.getuid()).pw_name
    peer = dict(address="localhost", user=user, host=pairing.public(folder/"server.pub"),
                key=pairing.public(key.with_suffix(".pub")))
    kid = pairing.validate(peer)
    keys = folder/"authorized"
    config = folder/"sshd_config"
    config.write_text(f"""HostKey {host}
AuthorizedKeysFile {keys}
AllowUsers {user}
AuthenticationMethods publickey
PasswordAuthentication no
KbdInteractiveAuthentication no
UsePAM yes
StrictModes yes
PermitRootLogin no
LogLevel VERBOSE
""")
    run("sudo", "-n", "/usr/sbin/sshd", "-t", "-f", config)
    with patch.object(deploy, "CURRENT", folder/".local/share/terminal-chat/current"):
        line = access.record(peer).replace('command="', f'command="HOME={folder} ')
    deploy.atomic(keys, (line+"\n").encode())
    deploy.atomic(state/"devices.json", json.dumps(dict(peers={kid: peer}, pending=None)).encode())
    deploy.atomic(state/"service.json", b'{"file":".ssh/authorized_keys2"}')
    hosts = folder/"known"
    hosts.write_text("termchat-pinned ssh-ed25519 " + peer["host"]+"\n")
    with patch.object(access, "STATE", state):
        cmd = access.command(peer, hosts)
    cmd.insert(1, f"-oProxyCommand=sudo -n /usr/sbin/sshd -i -e -f {config}")

    def reject(command, status):
        result = subprocess.run(command, capture_output=True, timeout=15)
        if result.returncode != status or result.stdout:
            raise RuntimeError((result.returncode, result.stderr))

    reject(cmd[:-1]+["id"], 1)
    unknown = cmd.copy()
    unknown[unknown.index("-i")+1] = str(folder/"stranger")
    reject(unknown, 255)
    hosts.write_text("termchat-pinned ssh-ed25519 "+peer["key"]+"\n")
    reject(cmd, 255)
    hosts.write_text("termchat-pinned ssh-ed25519 "+peer["host"]+"\n")
    with subprocess.Popen([folder/".local/bin/termchat", "--json", "host"], env=env,
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE) as endpoint:
        try:
            if not select.select([endpoint.stdout], [], [], 10)[0]:
                raise TimeoutError("host startup")
            if json.loads(endpoint.stdout.readline())["event"] != "waiting":
                raise RuntimeError("host not waiting")
            # Use the real client state machine. Keep the SSH pipe open until
            # both peers have exchanged Q/F and all receipts have arrived.
            result = subprocess.run([sys.executable, "-c", "import chat,sys;chat.connect(sys.argv[1:],True)",
                                     *cmd], input=b'{"text":"ping"}\n', capture_output=True, timeout=40)
            if result.returncode or [json.loads(line) for line in result.stdout.splitlines()] != [
                    dict(event="ready"), dict(event="delivered", id=1), dict(event="closed")]:
                raise RuntimeError((result.returncode, result.stdout, result.stderr))
            if endpoint.wait(5):
                raise RuntimeError("host exit")
            events = [json.loads(line) for line in endpoint.stdout]
            if events[1] != dict(event="message", id=1, text="ping"):
                raise RuntimeError("delivery")
        finally:
            endpoint.kill()
    deploy.atomic(state/"devices.json", b'{"peers":{},"pending":null}')
    reject(cmd, 1)
    print("PASS OpenSSH inetd transport, shell denial, unauthorized key, host mismatch and revocation")


if __name__ == "__main__":
    if os.environ.get("GITHUB_ACTIONS") != "true" or sys.platform != "linux":
        sys.exit("Run only on a disposable GitHub Ubuntu runner")
    with tempfile.TemporaryDirectory(dir=Path.home()) as d:
        exercise(Path(d))
