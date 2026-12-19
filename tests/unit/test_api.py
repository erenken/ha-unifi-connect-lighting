"""Isolated transport tests; no console or credentials are required."""

from __future__ import annotations

import json
import unittest
from pathlib import Path
from unittest.mock import MagicMock

import aiohttp

from custom_components.unifi_connect_lighting.api import (
    AuthenticationError,
    ConnectClient,
    ConnectError,
    ConnectPermissionError,
    ConsoleCertificateError,
    ConsoleRedirectError,
    InvalidHost,
    extract_devices,
    normalize_origin,
)


def response(status=200, payload=None, headers=None, error=None):
    """Create an aiohttp-style async context manager."""
    context = MagicMock()
    http = context.__aenter__.return_value
    http.status = status
    http.headers = headers or {}
    http.json.return_value = payload
    if error:
        http.json.side_effect = error
    return context


class TestOrigin(unittest.TestCase):
    def test_valid_origins(self):
        for supplied, expected in (
            ("192.0.2.1", "https://192.0.2.1"),
            ("console.example", "https://console.example"),
            ("http://console.example:8080/", "http://console.example:8080"),
            ("http://[2001:db8::1]:80", "http://[2001:db8::1]"),
            ("https://console.example:8443/", "https://console.example:8443"),
            ("[2001:db8::1]", "https://[2001:db8::1]"),
        ):
            with self.subTest(supplied=supplied):
                self.assertEqual(normalize_origin(supplied), expected)

    def test_reject_non_origins(self):
        for value in (
            "",
            "ftp://example.com",
            "http://user:pass@example.com",
            "http://example.com/path",
            "http://example.com?x=y",
            "https://user:pass@example.com",
            "https://example.com/a",
            "https://example.com?x=y",
            "https://example.com#x",
            "https://example.com:99999",
            "https://example.com:0",
            "https://example .com",
            "https://example.com\\anything",
        ):
            with self.subTest(value=value), self.assertRaises(InvalidHost):
                normalize_origin(value)


class TestPayload(unittest.TestCase):
    def test_plain_and_wrapped_list(self):
        records = [{"type": {"platform": "ULED-AC"}}]
        self.assertEqual(extract_devices(records), records)
        self.assertEqual(extract_devices({"data": records}), records)
        self.assertEqual(extract_devices([]), [])

    def test_invalid_payload_not_empty_inventory(self):
        with self.assertRaises(ConnectError):
            extract_devices({"err": "failure", "data": []})
        for value in (None, {}, {"data": {}}, {"data": [None]}, "not a list"):
            with self.subTest(value=value), self.assertRaises(ConnectError):
                extract_devices(value)


class TestClient(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        fixture = Path(__file__).parents[1] / "fixtures" / "connect_inventory.json"
        self.panel = json.loads(fixture.read_text(encoding="utf-8"))["data"][0]
        self.session = MagicMock()
        self.sample = [{"type": {"platform": "ULED-AC"}}]
        self.client = ConnectClient(self.session, "192.0.2.1", "test-user", "fake-password")
        self.session.post.return_value = response(headers={"x-csrf-token": "fake-csrf"})
        self.session.get.return_value = response(payload={"data": self.sample})

    async def test_automation_discovery(self):
        fixture = Path(__file__).parents[1] / "fixtures" / "automations.json"
        payload = json.loads(fixture.read_text(encoding="utf-8"))
        self.session.get.return_value = response(payload=payload)
        self.assertEqual(await self.client.get_automations(), payload["data"])
        args = self.session.get.call_args
        self.assertEqual(args.args[0], "https://192.0.2.1/proxy/connect/api/v2/automation")
        self.assertFalse(args.kwargs["allow_redirects"])
        self.session.post.assert_called_once()
        self.session.patch.assert_not_called()
        for bad in (None, {"data": [None]}, {"data": [], "total": 2}, {"err": "bad", "data": []}):
            self.session.get.return_value = response(payload=bad)
            with self.assertRaises(ConnectError):
                await self.client.get_automations()

    async def test_run_automation(self):
        await self.client.get_devices()
        self.session.post.reset_mock()
        self.session.post.return_value = response(
            payload={"err": None, "data": {"requestId": "request-1"}}
        )
        await self.client.run_automation("preset-a")
        args = self.session.post.call_args
        self.assertEqual(args.args[0], "https://192.0.2.1/proxy/connect/api/v2/automation/preset-a")
        self.assertNotIn("json", args.kwargs)
        self.assertNotIn("data", args.kwargs)
        self.assertFalse(args.kwargs["allow_redirects"])
        self.assertEqual(args.kwargs["headers"]["x-csrf-token"], "fake-csrf")
        for payload in (
            None,
            {"data": "OK"},
            {"data": {}},
            {"data": {"requestId": ""}},
            {"err": "failed"},
        ):
            self.session.post.return_value = response(payload=payload)
            with self.assertRaises(ConnectError):
                await self.client.run_automation("preset-a")
        self.session.post.reset_mock()
        with self.assertRaises(ConnectError):
            await self.client.run_automation("../devices")
        self.session.post.assert_not_called()
        self.session.post.return_value = response(status=401)
        with self.assertRaises(AuthenticationError):
            await self.client.run_automation("preset-a")
        self.session.post.assert_called_once()

    async def test_panel_commands(self):
        self.session.patch.return_value = response(payload={"err": None, "data": "OK"})
        for name, identifier, level in (
            ("off", "act-off", None),
            ("on", "act-on", None),
            ("dimming", "act-dim", 73),
            ("dimming", "act-dim", 46),
        ):
            await self.client.set_panel(self.panel, name, level)
            args = self.session.patch.call_args
            self.assertEqual(
                args.args[0], "https://192.0.2.1/proxy/connect/api/v2/devices/panel-1/status"
            )
            self.assertEqual(
                args.kwargs["json"],
                {"id": identifier, "name": name, "args": {"value": level} if level else {}},
            )
            self.assertEqual(args.kwargs["headers"]["x-csrf-token"], "fake-csrf")
            self.assertFalse(args.kwargs["allow_redirects"])
            self.assertTrue(args.kwargs["ssl"])

    async def test_reject_invalid_target_or_value(self):
        for device, action, value in (
            (self.panel, "reboot", None),
            (self.panel, "dimming", 0),
            (self.panel, "dimming", 101),
            (self.panel, "dimming", True),
            (dict(self.panel, id="../other"), "off", None),
            (dict(self.panel, online=False), "on", None),
            (dict(self.panel, type=dict(self.panel["type"], name="ULED-AT")), "on", None),
            (dict(self.panel, type=dict(self.panel["type"], supportedActions=[])), "off", None),
        ):
            with self.assertRaises(ConnectError):
                await self.client.set_panel(device, action, value)
        self.session.patch.assert_not_called()

    async def test_rejected_command_never_replayed(self):
        self.session.patch.return_value = response(401)
        with self.assertRaises(AuthenticationError):
            await self.client.set_panel(self.panel, "on")
        self.session.patch.assert_called_once()
        self.session.post.assert_called_once()
        await self.client.get_devices()
        self.assertEqual(self.session.post.call_count, 2)

    async def test_must_acknowledge_command(self):
        for result in (None, {"err": "failed", "data": "OK"}, {"data": "pending"}):
            self.session.patch.return_value = response(payload=result)
            with self.assertRaises(ConnectError):
                await self.client.set_panel(self.panel, "on")

    async def test_current_watts(self):
        for value in (12345, 0):
            sample = {"instantMW": value, "instantMA": 100, "dataTime": 1}
            self.session.get.return_value = response(payload={"err": None, "data": [sample]})
            self.assertEqual(await self.client.get_power(self.panel), value / 1000)
            args = self.session.get.call_args
            self.assertTrue(args.args[0].endswith("/devices/panel-1/powerStats"))
            self.assertEqual(args.kwargs["params"], {"interval": "15m", "current": "true"})
        for samples in ([], [{}], [{"instantMW": False}], [{"instantMW": -1}]):
            self.session.get.return_value = response(payload={"data": samples})
            with self.assertRaises(ConnectError):
                await self.client.get_power(self.panel)

    async def test_login_and_poll_reuse(self):
        self.assertEqual(await self.client.get_devices(), self.sample)
        self.assertEqual(await self.client.get_devices(), self.sample)
        self.session.post.assert_called_once()
        login_args = self.session.post.call_args
        self.assertEqual(login_args.args[0], "https://192.0.2.1/api/auth/login")
        self.assertTrue(login_args.kwargs["ssl"])
        self.assertFalse(login_args.kwargs["allow_redirects"])
        self.assertEqual(self.session.get.call_count, 2)
        args = self.session.get.call_args
        self.assertEqual(args.args[0], "https://192.0.2.1/proxy/connect/api/v2/devices")
        self.assertEqual(args.kwargs["params"], {"shadow": "true"})
        self.assertEqual(args.kwargs["headers"]["x-csrf-token"], "fake-csrf")
        self.assertFalse(args.kwargs["allow_redirects"])

    async def test_expired_session_reauth_once(self):
        self.session.post.side_effect = [
            response(headers={"x-csrf-token": "first"}),
            response(headers={"x-csrf-token": "second"}),
        ]
        self.session.get.side_effect = [response(401), response(payload=self.sample)]
        self.assertEqual(await self.client.get_devices(), self.sample)
        self.assertEqual(self.session.post.call_count, 2)
        self.assertEqual(self.session.get.call_args.kwargs["headers"]["x-csrf-token"], "second")
        self.assertEqual(self.session.cookie_jar.clear.call_count, 2)

    async def test_repeated_401_does_not_loop(self):
        self.session.get.return_value = response(401)
        with self.assertRaises(AuthenticationError):
            await self.client.get_devices()
        self.assertEqual(self.session.get.call_count, 2)
        self.assertEqual(self.session.post.call_count, 2)

    async def test_rejected_login(self):
        self.session.post.return_value = response(401)
        with self.assertRaises(AuthenticationError):
            await self.client.get_devices()
        self.session.get.assert_not_called()

    async def test_permission_denied_not_retried(self):
        self.session.get.return_value = response(403)
        with self.assertRaises(ConnectPermissionError):
            await self.client.get_devices()
        self.session.post.assert_called_once()
        self.session.get.assert_called_once()

    async def test_http_failure_not_empty_inventory(self):
        self.session.get.return_value = response(503)
        with self.assertRaisesRegex(ConnectError, "503"):
            await self.client.get_devices()

    async def test_bad_json(self):
        self.session.get.return_value = response(error=ValueError("invalid JSON"))
        with self.assertRaisesRegex(ConnectError, "did not return JSON"):
            await self.client.get_devices()

    async def test_network_error_sanitizes_exception(self):
        self.session.get.side_effect = aiohttp.ClientConnectionError("fake-private-info")
        with self.assertRaisesRegex(ConnectError, "^Unable to fetch Connect devices$"):
            await self.client.get_devices()

    async def test_tls_opt_out_explicit(self):
        client = ConnectClient(
            self.session, "192.0.2.1", "test-user", "fake-password", verify_ssl=False
        )
        await client.get_devices()
        self.assertEqual(self.session.post.call_args.args[0], "https://192.0.2.1/api/auth/login")
        self.assertFalse(self.session.post.call_args.kwargs["ssl"])
        self.assertFalse(self.session.get.call_args.kwargs["ssl"])

    async def test_http_requires_explicit_scheme_and_preserves_port(self):
        origin = "http://console.example:8080"
        client = ConnectClient(self.session, origin, "test-user", "fake-password")
        await client.get_devices()
        self.assertEqual(self.session.post.call_args.args[0], origin + "/api/auth/login")
        self.assertEqual(
            self.session.get.call_args.args[0], origin + "/proxy/connect/api/v2/devices"
        )
        for request in (self.session.post, self.session.get):
            self.assertFalse(request.call_args.kwargs["allow_redirects"])

    async def test_tls_failure_never_downgrades(self):
        self.session.post.side_effect = aiohttp.ClientSSLError(MagicMock(), OSError())
        with self.assertRaises(ConnectError):
            await self.client.get_devices()
        self.session.post.assert_called_once()
        self.assertTrue(self.session.post.call_args.kwargs["ssl"])
        self.session.get.assert_not_called()

    async def test_redirect_rejected(self):
        client = ConnectClient(
            self.session, "http://console.example", "user", "fake", verify_ssl=False
        )
        self.session.post.return_value = response(
            301, headers={"Location": "https://console.example"}
        )
        with self.assertRaisesRegex(ConsoleRedirectError, "301"):
            await client.get_devices()
        self.session.post.assert_called_once()
        self.session.get.assert_not_called()

    async def test_inventory_redirect_rejected(self):
        self.session.get.return_value = response(302)
        with self.assertRaises(ConsoleRedirectError):
            await self.client.get_devices()
        self.session.get.assert_called_once()

    async def test_certificate_verification_failure(self):
        self.session.post.side_effect = aiohttp.ClientConnectorCertificateError(
            MagicMock(), ValueError("untrusted")
        )
        with self.assertRaises(ConsoleCertificateError):
            await self.client.get_devices()
        self.session.post.assert_called_once()
        self.session.get.assert_not_called()
