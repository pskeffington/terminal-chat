"""Per-login service test using a disposable program and isolated home."""
import os
from pathlib import Path
import sys
import tempfile
import time

if os.environ.get("GITHUB_ACTIONS") != "true" or sys.platform != "darwin":
    sys.exit("Disposable macOS CI only")

with tempfile.TemporaryDirectory(dir=Path.home()) as tmp:
    os.environ["HOME"] = tmp
    import services
    import deploy
    deploy.private(deploy.STATE)
    services.LABEL += ".test"+str(os.getpid())
    marker = deploy.HOME/"started"
    services.BIN.parent.mkdir(parents=True)
    services.BIN.write_text(f'#!/bin/sh\necho started >> "{marker}"\n')
    services.BIN.chmod(0o700)
    domain = f"gui/{os.getuid()}/"+services.LABEL
    try:
        services.configure("login")
        for count in (1, 2):
            for _ in range(100):
                if marker.exists() and len(marker.read_text().splitlines()) >= count:
                    break
                time.sleep(.1)
            else:
                raise TimeoutError("LaunchAgent did not start")
            if count == 1:
                services.manager("launchctl", "kickstart", "-k", domain)
    finally:
        services.configure("off")
    if services.unit().exists():
        raise RuntimeError("LaunchAgent left behind")
    print("PASS launchd startup, restart and removal")
