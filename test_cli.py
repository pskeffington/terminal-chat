import json
import subprocess
import sys
import unittest


class Automation(unittest.TestCase):
    def join(self, body, data=b""):
        # Substitute only the SSH child. Exercise CLI, pipes and reaping.
        program = f"""
import chat, sys
launch = chat.subprocess.Popen
def fake(command, **kw):
    required = {{'-T','-x','-a','-oBatchMode=yes','-oStrictHostKeyChecking=yes',
                '-oClearAllForwardings=yes','-oControlPath=none'}}
    assert required.issubset(command)
    return launch([sys.executable, '-c', 'import os,sys;'+{body!r}], **kw)
chat.subprocess.Popen = fake
sys.exit(chat.cli())
"""
        return subprocess.run([sys.executable, "-c", program, "--json", "join",
                               "local", "/tmp/termchat-abcdefgh"],
                              input=data, capture_output=True, timeout=8)

    def test_reconnect_without_replay(self):
        for _ in range(2):
            result = self.join("print('terminal-chat/2',flush=True);"
                               "assert sys.stdin.readline().strip()=='terminal-chat/2';"
                               "assert sys.stdin.readline().strip()=='M test'",
                               b'{"text":"test"}\n')
            self.assertEqual(result.returncode, 5)
            self.assertEqual(json.loads(result.stderr), dict(event="error",
                             category="transport", code=5, unconfirmed=1))
            self.assertEqual(json.loads(result.stdout), dict(event="ready"))

    def test_bad_input(self):
        for data in (b'{', b'{"text":"a\\nb"}', b'{"text":1}', b'\xff'):
            result = self.join("print('terminal-chat/2',flush=True);sys.stdin.read()", data)
            self.assertEqual(result.returncode, 2)
            self.assertEqual(json.loads(result.stderr)["category"], "input")
            self.assertEqual(json.loads(result.stdout), dict(event="ready"))

    def test_protocol(self):
        result = self.join("print('wrong')")
        self.assertEqual(result.returncode, 3)
        self.assertFalse(result.stdout)
        self.assertEqual(json.loads(result.stderr)["category"], "protocol")
