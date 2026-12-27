"""Check a waiting host from a second machine using real SSH."""
import json
import pathlib
import subprocess
import sys

if len(sys.argv) != 3:
    sys.exit("Usage: python3 smoke.py USER@HOST /tmp/termchat-ROOM")

chat = pathlib.Path(__file__).with_name("chat.py")
result = subprocess.run([sys.executable, str(chat), "--json", "join", *sys.argv[1:]],
                        input=b'{"text":"terminal-chat SSH smoke test"}\n',
                        stdout=subprocess.PIPE, timeout=50, check=True)
events = [json.loads(line) for line in result.stdout.splitlines()]
if events != [{"event": "ready"}, {"event": "delivered", "id": 1}, {"event": "closed"}]:
    sys.exit("Unexpected event sequence")
print("PASS - SSH handshake, message delivery and clean shutdown")
