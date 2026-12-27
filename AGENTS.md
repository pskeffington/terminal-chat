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
