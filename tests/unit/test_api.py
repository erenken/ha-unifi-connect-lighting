"""Isolated transport tests; no console or credentials are required."""

from __future__ import annotations

import unittest
from unittest.mock import MagicMock

import aiohttp

from custom_components.unifi_connect_lighting.api import (
    AuthenticationError,
    ConnectClient,
    ConnectError,
    ConnectPermissionError,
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
            ("https://console.example:8443/", "https://console.example:8443"),
            ("[2001:db8::1]", "https://[2001:db8::1]"),
        ):
            with self.subTest(supplied=supplied):
                self.assertEqual(normalize_origin(supplied), expected)

    def test_reject_non_origins(self):
        for value in (
            "",
            "http://example.com",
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
        for value in (None, {}, {"data": {}}, {"data": [None]}, "not a list"):
            with self.subTest(value=value), self.assertRaises(ConnectError):
                extract_devices(value)


class TestClient(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.session = MagicMock()
        self.sample = [{"type": {"platform": "ULED-AC"}}]
        self.client = ConnectClient(self.session, "192.0.2.1", "test-user", "fake-password")
        self.session.post.return_value = response(headers={"x-csrf-token": "fake-csrf"})
        self.session.get.return_value = response(payload={"data": self.sample})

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
        self.assertFalse(self.session.post.call_args.kwargs["ssl"])
        self.assertFalse(self.session.get.call_args.kwargs["ssl"])

    async def test_redirect_rejected(self):
        self.session.post.return_value = response(302)
        with self.assertRaisesRegex(ConnectError, "302"):
            await self.client.get_devices()
        self.session.get.assert_not_called()
