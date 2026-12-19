"""Private, local UniFi OS API client (discovery only)."""

from __future__ import annotations

import asyncio
from typing import Any

import aiohttp
from yarl import URL

LOGIN_PATH = "/api/auth/login"
DEVICES_PATH = "/proxy/connect/api/v2/devices"
REQUEST_TIMEOUT = 15


class ConnectError(Exception):
    """A Connect request failed."""


class AuthenticationError(ConnectError):
    """Local credentials or session were rejected."""


class ConnectPermissionError(ConnectError):
    """The account lacks Connect permissions."""


class InvalidHost(ValueError):
    """The console address is not an HTTPS origin."""


def normalize_origin(host: str) -> str:
    """Accept a hostname/IP/HTTPS origin; never send credentials over HTTP."""
    if not isinstance(host, str) or not host.strip():
        raise InvalidHost("Enter a console hostname or HTTPS origin")
    value = host.strip()
    if any(c.isspace() for c in value) or "\\" in value:
        raise InvalidHost("Invalid console host")
    if "://" not in value:
        value = "https://" + value
    try:
        url = URL(value)
        if (
            url.scheme != "https"
            or not url.host
            or url.user is not None
            or url.password is not None
            or url.path not in ("", "/")
            or url.query_string
            or url.fragment
            or "?" in value
            or "#" in value
        ):
            raise InvalidHost("Enter only a console HTTPS origin")
        # Reading port also validates its numeric range.
        if url.port is None or not 1 <= url.port <= 65535:
            raise InvalidHost("Invalid console port")
        return str(url.origin())
    except (TypeError, ValueError, UnicodeError) as err:
        raise InvalidHost("Invalid console HTTPS origin") from err


def extract_devices(payload: Any) -> list[dict[str, Any]]:
    """Parse the known Connect v2 list format; reject unexpected envelopes."""
    if isinstance(payload, dict):
        payload = payload.get("data")
    if not isinstance(payload, list) or not all(isinstance(item, dict) for item in payload):
        raise ConnectError("Unexpected Connect device-list response format")
    return payload


class ConnectClient:
    """Isolate one console's credentials and cookies in a dedicated session."""

    def __init__(
        self,
        session: aiohttp.ClientSession,
        host: str,
        username: str,
        password: str,
        *,
        verify_ssl: bool = True,
    ) -> None:
        self.origin = normalize_origin(host)
        self._session = session
        self._username = username
        self._password = password
        self._verify_ssl = verify_ssl
        self._lock = asyncio.Lock()
        self._authenticated = False
        self._csrf: str | None = None

    async def _login(self) -> None:
        self._authenticated = False
        self._csrf = None
        self._session.cookie_jar.clear()
        try:
            async with self._session.post(
                self.origin + LOGIN_PATH,
                json={
                    "username": self._username,
                    "password": self._password,
                    "remember": True,
                },
                ssl=self._verify_ssl,
                allow_redirects=False,
                timeout=aiohttp.ClientTimeout(total=REQUEST_TIMEOUT),
            ) as response:
                if response.status in (400, 401, 403):
                    raise AuthenticationError("Console login rejected")
                if response.status != 200:
                    raise ConnectError(f"Console login returned HTTP {response.status}")
                self._csrf = response.headers.get("x-csrf-token")
                self._authenticated = True
        except (aiohttp.ClientError, asyncio.TimeoutError) as err:
            raise ConnectError("Unable to reach console login") from err

    async def get_devices(self) -> list[dict[str, Any]]:
        """Get current device records, relogging once on expired session."""
        async with self._lock:
            if not self._authenticated:
                await self._login()
            for attempt in range(2):
                headers = {"Accept": "application/json"}
                if self._csrf:
                    headers["x-csrf-token"] = self._csrf
                try:
                    async with self._session.get(
                        self.origin + DEVICES_PATH,
                        params={"shadow": "true"},
                        headers=headers,
                        ssl=self._verify_ssl,
                        allow_redirects=False,
                        timeout=aiohttp.ClientTimeout(total=REQUEST_TIMEOUT),
                    ) as response:
                        if response.status == 401:
                            self._authenticated = False
                        elif response.status == 403:
                            raise ConnectPermissionError("Connect access denied")
                        elif response.status != 200:
                            raise ConnectError(
                                f"Connect device list returned HTTP {response.status}"
                            )
                        else:
                            try:
                                payload = await response.json()
                            except (ValueError, aiohttp.ContentTypeError) as err:
                                raise ConnectError(
                                    "Connect device list did not return JSON"
                                ) from err
                            self._csrf = response.headers.get("x-csrf-token", self._csrf)
                            return extract_devices(payload)
                except (aiohttp.ClientError, asyncio.TimeoutError) as err:
                    raise ConnectError("Unable to fetch Connect devices") from err
                if attempt == 0:
                    await self._login()
            raise AuthenticationError("Connect session rejected after re-login")
