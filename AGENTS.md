# Terminal chat contributor guide

Keep chat.py responsible for SSH, room lifetime and CLI exits. Keep framing,
event rendering and the v2 session in session.py. transport.py owns bounded
output and readiness. The caller owns each descriptor. Restore blocking
flags, close sockets, remove private rooms and reap SSH on every exit.

Support standard-library Python 3.9+ on Linux and macOS. Preserve strict host
verification, SSH authentication and forwarding restrictions. Never log
conversation contents or credentials. Never add network listeners. Treat
room names, terminal escape sequences and JSON input as untrusted.

Read docs/protocol.md before changing the wire. Never acknowledge incomplete
local output. Preserve per-direction order, limit retained data and enforce
deadlines even if a peer continues sending partial frames. Keep machine
stdout reserved for JSON Lines and avoid automatic replay.

Run python3 -m unittest discover -v, python3 bench.py --count 50000 and
git diff --check. Run python3 windows.py for window changes. Compare paired
baseline runs for performance claims. Record OS, Python, commit and skipped
checks. Require the Linux and arm64 macOS matrix. A local bridge exercise
does not establish SSH interoperability. Run smoke.py only with an authorized
host. Keep synthetic benchmark summaries separate from conversation data.

## Endpoint releases

Follow ROADMAP.md for interface work. The target is an IRC-style room in
the invoking Bash terminal. Use endpoint.py for installed commands. Keep
the TUI separate from JSON Lines so multiple DOTs can participate without
a display. Freeze interface.py (legacy Tk) during migration. Do not add
desktop windows, web views or GUI dependencies. Test with a pseudo-terminal
and no display. One-click launch must enter the terminal experience. Preserve
the separate legacy chat.py entry point. deploy.py owns version links,
pairing.py owns the trust registry, access.py owns the restricted SSH gate
and services.py owns optional per-user autostart. A single-use invitation
does not authenticate a device. Require independent fingerprint approval,
a signed receipt, strict pinning and a forced restricted command. Never
fall back from a paired connection to a personal key or password. Do not
alter existing SSH files or enable a service without informed consent.

Use isolated HOME fixtures for installs and synthetic, disposable keys.
Run the full tests, desktop-file-validate Terminal-Chat.desktop, sh -n
install.sh and python3 package.py. Keep the real OpenSSH inetd job, systemd
and launchd exercises and ARM64 package installation separate from physical
tests. Keep release keys, operator approvals, conversation data, host
identifiers and generated packages out of Git. Never substitute a test
signature for an approved release signature. Follow docs/deployment.md.
