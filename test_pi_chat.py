import asyncio
import json
import socket
import unittest
from unittest.mock import patch

import pi_chat as pi


class RoomTest(unittest.IsolatedAsyncioTestCase):
    async def test_room(self):
        peers = {n: dict(user=n) for n in ("human", "dotA", "dotB")}
        room = pi.Room()
        with patch.object(
                pi.pairing, "load", return_value=dict(peers=peers)), patch.object(
                pi.pairing, "validate", side_effect=lambda p: p["user"]):
            tasks = []

            async def connect(name):
                left, right = socket.socketpair()
                server = await asyncio.open_unix_connection(sock=left)
                tasks.append(asyncio.create_task(room.handle(*server)))
                r, w = await asyncio.open_unix_connection(sock=right)
                w.write((name + "\n").encode())
                self.addCleanup(w.close)
                return r, w

            async def event(reader, kind):
                for _ in range(5):
                    obj = json.loads(await asyncio.wait_for(reader.readline(), 2))
                    if obj["event"] == kind:
                        return obj
                self.fail(kind)

            try:
                unknown, _ = await connect("unknown")
                self.assertEqual(await asyncio.wait_for(unknown.read(), 2), b"")
                h, hw = await connect("human")
                a, aw = await connect("dotA")
                b, bw = await connect("dotB")
                for r in (h, a, b):
                    await event(r, "ready")
                hw.write(b'{"text":"hello","sender":"admin"}\n')
                first = await event(a, "message")
                self.assertTrue(first["sender"].startswith("human@"))
                self.assertEqual(first, await event(b, "message"))
                aw.write(b'{"text":"reply"}\n')
                self.assertEqual((await event(b, "message"))["text"], "reply")
                self.assertEqual((await event(h, "message"))["text"], "reply")
                bw.write(b'{"text":"/quit"}\n')
                self.assertEqual((await event(a, "message"))["text"], "/quit")
                self.assertEqual((await event(h, "message"))["text"], "/quit")
                bw.close()
                self.assertEqual(len((await event(h, "leave"))["members"]), 2)
                hw.write(b'{"text":"still here"}\n')
                self.assertEqual((await event(a, "message"))["text"], "still here")
                aw.close()
                hw.close()
            finally:
                for task in tasks:
                    task.cancel()
                await asyncio.gather(*tasks, return_exceptions=True)

    def test_discovery(self):
        peer = dict(address=pi.HOST)
        with patch.object(pi.pairing, "load", return_value=dict(peers={"pin": peer})), \
                patch.object(pi.pairing, "validate", return_value="pin"), \
                patch.object(pi.socket, "getaddrinfo", return_value=[1]) as resolve:
            self.assertEqual(pi.connector(), peer)
            resolve.assert_called_once_with(pi.HOST, 22, type=pi.socket.SOCK_STREAM)
            peer["address"] = "unknown.local"
            with self.assertRaises(ValueError):
                pi.connector()
