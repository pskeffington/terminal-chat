"""Exercise real systemd restart on an isolated hosted Ubuntu worker."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

if os.environ.get("GITHUB_ACTIONS") != "true" or sys.platform != "linux":
    sys.exit("Disposable Linux CI runner required")


def run(*args):
    return subprocess.check_output(args, text=True, timeout=30).strip()


with tempfile.TemporaryDirectory(dir=Path.home()) as tmp:
    home = Path(tmp)
    os.environ["HOME"] = tmp
    import deploy
    import services
    deploy.install()
    handler = home/"dot"
    handler.write_text("#!/bin/sh\nexec /bin/cat >/dev/null\n")
    handler.chmod(0o700)
    unit = services.definition(str(handler)).decode()
    fixture = home/"termchat-check.service"
    fixture.write_text(unit)
    run("systemd-analyze", "verify", fixture)
    state = deploy.STATE
    deploy.atomic(state/"service.json", b'{"file":".ssh/authorized_keys2"}')
    name = "termchat-check-"+str(os.getpid())
    # Use the host runner's transient manager with the unprivileged runner UID.
    # Only this disposable HOME and its Unix socket participate.
    run("sudo", "-n", "systemd-run", "--unit="+name, "--uid="+str(os.getuid()),
        "--setenv=HOME="+tmp, "--property=Restart=always", "--property=KillMode=mixed", "--property=RestartSec=1",
        "--property=StandardOutput=null", "--property=StandardError=null",
        str(deploy.BIN), "run-dot", str(handler))
    try:
        def wait(old=None):
            for _ in range(100):
                pid = run("systemctl", "show", name, "-p", "MainPID", "--value")
                if pid not in ("0", old) and (state/"room").is_socket():
                    return pid
                time.sleep(.1)
            raise TimeoutError("No active room after restart")
        pid = wait()
        for _ in range(3):
            run("sudo", "-n", "systemctl", "restart", name)
            pid = wait(pid)
    finally:
        run("sudo", "-n", "systemctl", "stop", name)
    if (state/"room").exists():
        raise RuntimeError("Stale Unix socket")
    print("PASS systemd transient unit restart and cleanup")
