"""Synthetic Connect binary frames and a local, credential-free WebSocket server."""

import asyncio
import json
import struct
import unittest
import zlib
from unittest.mock import Mock

import aiohttp
from aiohttp import web
from aiohttp.test_utils import TestServer

from custom_components.unifi_connect_lighting.api import (
    ConnectClient,
    ConsoleRedirectError,
    reject_socket_redirects,
)
from custom_components.unifi_connect_lighting.websocket import MAX_MESSAGE, panel_update


def event(name="DEVICE_UPDATED", model="ULED-AC", level=53):
    header = {"type": "event", "name": name}
    device = {
        "id": "panel-1",
        "type": {"name": model, "platform": "ULP3AC"},
        "shadow": {"o": True, "v": level},
    }
    result = b""
    for kind, data in enumerate((header, device), 1):
        payload = json.dumps(data).encode()
        result += struct.pack(">BBBBI", kind, 1, 0, 0, len(payload)) + payload
    return result


class TestFrames(unittest.TestCase):
    def test_only_supported_updates(self):
        self.assertEqual(panel_update(event()), ("panel-1", True, 53))
        for packet in (
            event(name="UID_ITEM_STATUS_UPDATED"),
            event(model="UDIM-AC"),
            event(level=101),
            event(level=False),
            b"",
            event()[:-1],
            event() + b"extra",
            event()[:2] + b"\x01" + event()[3:],
            event().replace(b"{", b"!"),
            bytes(MAX_MESSAGE + 1),
        ):
            self.assertIsNone(panel_update(packet))


class TestSocket(unittest.IsolatedAsyncioTestCase):
    async def test_local_socket(self):
        sent = []

        async def handler(request):
            ws = web.WebSocketResponse()
            await ws.prepare(request)
            sent.append(await ws.receive_bytes())
            await ws.send_bytes(event(model="UDIM-AC"))
            await ws.send_bytes(event())
            await ws.close()
            return ws

        app = web.Application()
        app.router.add_get("/proxy/connect/", handler)
        update = Mock()
        async with TestServer(app) as server, aiohttp.ClientSession() as session:
            client = ConnectClient(session, str(server.make_url("/")), "test", "fake")
            async with asyncio.timeout(5):
                await client.listen(update)
        update.assert_called_once_with("panel-1", True, 53)
        packet = sent[0]
        parts = []
        for kind in (1, 2):
            self.assertEqual(packet[:4], bytes([kind, kind, 1, 0]))
            size = int.from_bytes(packet[4:8], "big")
            parts.append(json.loads(zlib.decompress(packet[8 : 8 + size])))
            packet = packet[8 + size :]
        self.assertEqual(packet, b"")
        self.assertEqual(parts[0]["action"], "set_info")
        self.assertEqual(parts[0]["type"], "request")
        self.assertEqual(parts[1], {"platform": "web"})

    async def test_redirect_is_blocked(self):
        async def redirect(request):
            raise web.HTTPFound("/unexpected")

        app = web.Application()
        app.router.add_get("/proxy/connect/", redirect)
        async with (
            TestServer(app) as server,
            aiohttp.ClientSession(trace_configs=[reject_socket_redirects()]) as session,
        ):
            client = ConnectClient(session, str(server.make_url("/")), "test", "fake")
            with self.assertRaises(ConsoleRedirectError):
                await client.listen(Mock())
