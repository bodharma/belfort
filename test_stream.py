import asyncio
import unittest
from unittest.mock import patch

from aiohttp import web, WSMsgType
from aiohttp.test_utils import TestClient, TestServer

import server


class FailoverTest(unittest.IsolatedAsyncioTestCase):
    async def test_pcm(self):
        frame = bytes.fromhex("0100020003000400")
        self.assertEqual(server.audio_packets(frame, "AssemblyAI"), [bytes.fromhex("01000300"), bytes.fromhex("02000400")])
        self.assertEqual(server.audio_packets(frame, "Deepgram"), [frame])

    async def exercise(self, first, fail_both=False):
        order, active, overlap = [], set(), []
        rep = bytes.fromhex("0100") * server.FRAMES
        meeting = bytes.fromhex("0200") * server.FRAMES
        stereo = bytes.fromhex("01000200") * server.FRAMES
        second = next(p for p in server.PROVIDERS if p != first)
        stop_count = []
        async def upstream(request):
            provider = request.match_info["provider"]
            channel = int(request.match_info["channel"])
            socket = web.WebSocketResponse()
            await socket.prepare(request)
            active.add((provider, channel))
            if len({p for p, _ in active}) > 1:
                overlap.append(True)
            try:
                async for msg in socket:
                    if msg.type == WSMsgType.TEXT:
                        stop_count.append(provider)
                        break
                    if provider == "AssemblyAI":
                        self.assertEqual(msg.data, [rep, meeting][channel])
                        await socket.send_json({"type":"Turn","turn_order":0,"end_of_turn":True,
                                                "transcript":server.SOURCES[channel],"words":[{"start":10}]})
                    else:
                        self.assertEqual(msg.data, stereo)
                        for i, label in enumerate(server.SOURCES):
                            await socket.send_json({"type":"Results","is_final":True,"start":0.01,
                                                    "duration":0.08,"channel_index":[i,2],
                                                    "channel":{"alternatives":[{"transcript":label}]}})
                    if provider == first or fail_both:
                        await socket.close()
                        break
            finally:
                active.discard((provider,channel))
            return socket

        mock = web.Application()
        mock.router.add_get("/{provider}/{channel}", upstream)
        async with TestServer(mock) as vendor:
            async def connect(stack, http, provider):
                order.append(provider)
                return [await stack.enter_async_context(http.ws_connect(vendor.make_url(f"/{provider}/{i}")))
                        for i in range(2 if provider == "AssemblyAI" else 1)]
            original = server.transcribe
            async def hooked(client, http, first):
                await original(client, http, first, connect)
            with patch.object(server, "transcribe", hooked):
                async with TestClient(TestServer(server.app())) as local:
                    headers = {"Host":"127.0.0.1:8746","Origin":"http://127.0.0.1:8746"}
                    socket = await local.ws_connect("/api/live?first=" + first, headers=headers)
                    events = []
                    async with asyncio.timeout(6):
                        while True:
                            result = await socket.receive_json()
                            events.append(result)
                            if result["type"] == "live":
                                await socket.send_bytes(stereo)
                            if result["type"] == "turn" and result["provider"] == second:
                                if not fail_both and len([e for e in events if e.get("provider") == second and e["type"] == "turn"]) == 2:
                                    await socket.send_str("stop")
                            if result["type"] == "end":
                                break
                    await socket.close()
        self.assertEqual(order, [first, second])
        self.assertFalse(overlap)
        self.assertTrue(any(e["type"] == "gap" for e in events))
        self.assertTrue(any(e["type"] == "turn" and e["provider"] == first for e in events))
        if not fail_both:
            self.assertEqual({e["source"] for e in events if e["type"] == "turn" and e["provider"] == second}, set(server.SOURCES))
            self.assertTrue(stop_count)

    async def test_assembly_first(self):
        await self.exercise("AssemblyAI")

    async def test_deepgram_first(self):
        await self.exercise("Deepgram")

    async def test_both_fail(self):
        await self.exercise("AssemblyAI", fail_both=True)


if __name__ == "__main__":
    unittest.main()
