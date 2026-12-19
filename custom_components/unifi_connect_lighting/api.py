"""Local UniFi OS API client."""

from __future__ import annotations

import asyncio
import re
from collections.abc import Callable
from typing import Any

import aiohttp
from yarl import URL

from .models import is_ac_panel, panel_actions
from .websocket import MAX_MESSAGE, client_info, panel_update

LOGIN_PATH = "/api/auth/login"
DEVICES_PATH = "/proxy/connect/api/v2/devices"
AUTOMATIONS_PATH = "/proxy/connect/api/v2/automation"
REQUEST_TIMEOUT = 15


def reject_socket_redirects() -> aiohttp.TraceConfig:
    """ws_connect has no allow_redirects option. Keep the session on this console."""
    trace = aiohttp.TraceConfig()

    async def reject(session, context, params):
        raise ConsoleRedirectError("Console WebSocket redirected")

    trace.on_request_redirect.append(reject)
    return trace


class ConnectError(Exception):
    """A Connect request failed."""


class ConsoleRedirectError(ConnectError):
    """The configured URL redirected instead of serving the API."""


class ConsoleCertificateError(ConnectError):
    """TLS certificate verification failed."""


def _reject_redirect(status: int) -> None:
    if status in (301, 302, 303, 307, 308):
        raise ConsoleRedirectError(
            f"Console returned HTTP {status}. Use the direct HTTPS console address."
        )


class AuthenticationError(ConnectError):
    """Local credentials or session were rejected."""


class ConnectPermissionError(ConnectError):
    """The account lacks Connect permissions."""


class InvalidHost(ValueError):
    """The console address is not an HTTP or HTTPS origin."""


def normalize_origin(host: str) -> str:
    """Default to HTTPS. Only an explicit http:// origin enables cleartext."""
    if not isinstance(host, str) or not host.strip():
        raise InvalidHost("Enter a console hostname or HTTP(S) origin")
    value = host.strip()
    if any(c.isspace() for c in value) or "\\" in value:
        raise InvalidHost("Invalid console host")
    if "://" not in value:
        value = "https://" + value
    try:
        url = URL(value)
        if (
            url.scheme not in ("https", "http")
            or not url.host
            or url.user is not None
            or url.password is not None
            or url.path not in ("", "/")
            or url.query_string
            or url.fragment
            or "?" in value
            or "#" in value
        ):
            raise InvalidHost("Enter only a console HTTP(S) origin")
        # Reading port also validates its numeric range.
        if url.port is None or not 1 <= url.port <= 65535:
            raise InvalidHost("Invalid console port")
        return str(url.origin())
    except (TypeError, ValueError, UnicodeError) as err:
        raise InvalidHost("Invalid console HTTP(S) origin") from err


def extract_devices(payload: Any) -> list[dict[str, Any]]:
    """Parse the known Connect v2 list format; reject unexpected envelopes."""
    if isinstance(payload, dict):
        if payload.get("err"):
            raise ConnectError("Connect reported a device-list error")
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
                _reject_redirect(response.status)
                if response.status in (400, 401, 403):
                    raise AuthenticationError("Console login rejected")
                if response.status != 200:
                    raise ConnectError(f"Console login returned HTTP {response.status}")
                self._csrf = response.headers.get("x-csrf-token")
                self._authenticated = True
        except aiohttp.ClientConnectorCertificateError as err:
            raise ConsoleCertificateError("Console certificate verification failed") from err
        except (aiohttp.ClientError, asyncio.TimeoutError) as err:
            raise ConnectError("Unable to reach console login") from err

    async def _request(
        self, path: str, *, params=None, command=None, post=False, label: str
    ) -> Any:
        """Serialize requests. Retry expired reads once, never replay a write."""
        write = post or command is not None
        async with self._lock:
            if not self._authenticated:
                await self._login()
            for attempt in range(2):
                headers = {"Accept": "application/json"}
                if self._csrf:
                    headers["x-csrf-token"] = self._csrf
                elif write:
                    raise ConnectError("Missing CSRF token for Connect control")
                if post:
                    send, options = self._session.post, {}
                elif command is not None:
                    send, options = self._session.patch, {"json": command}
                else:
                    send, options = self._session.get, {"params": params}
                try:
                    async with send(
                        self.origin + path,
                        **options,
                        headers=headers,
                        ssl=self._verify_ssl,
                        allow_redirects=False,
                        timeout=aiohttp.ClientTimeout(total=REQUEST_TIMEOUT),
                    ) as response:
                        _reject_redirect(response.status)
                        if response.status == 401:
                            self._authenticated = False
                            if write or attempt:
                                raise AuthenticationError("Console session rejected")
                        elif response.status == 403:
                            raise ConnectPermissionError("Connect access denied")
                        elif response.status != 200:
                            raise ConnectError(f"Connect {label} returned HTTP {response.status}")
                        else:
                            try:
                                payload = await response.json()
                            except (ValueError, aiohttp.ContentTypeError) as err:
                                raise ConnectError(f"Connect {label} did not return JSON") from err
                            self._csrf = response.headers.get("x-csrf-token", self._csrf)
                            return payload
                except aiohttp.ClientConnectorCertificateError as err:
                    raise ConsoleCertificateError(
                        "Console certificate verification failed"
                    ) from err
                except (aiohttp.ClientError, asyncio.TimeoutError) as err:
                    raise ConnectError(f"Unable to fetch Connect {label}") from err
                await self._login()

    async def listen(self, update: Callable[[str, bool, int], None]) -> None:
        """Share the local login cookies without holding the REST lock while listening."""
        url = URL(self.origin + "/proxy/connect/")
        url = url.with_scheme("wss" if url.scheme == "https" else "ws")
        async with asyncio.timeout(REQUEST_TIMEOUT):
            socket = await self._session.ws_connect(
                url,
                origin=self.origin,
                ssl=self._verify_ssl,
                heartbeat=30,
                max_msg_size=MAX_MESSAGE,
            )
        async with socket:
            loop = asyncio.get_running_loop()
            next_info = loop.time()
            while not socket.closed:
                if loop.time() >= next_info:
                    await socket.send_bytes(client_info())
                    next_info = loop.time() + 60
                try:
                    async with asyncio.timeout_at(next_info):
                        message = await socket.receive()
                except TimeoutError:
                    continue
                if message.type == aiohttp.WSMsgType.BINARY:
                    event = panel_update(message.data)
                    if event:
                        update(*event)
                elif message.type in (
                    aiohttp.WSMsgType.CLOSE,
                    aiohttp.WSMsgType.CLOSING,
                    aiohttp.WSMsgType.CLOSED,
                    aiohttp.WSMsgType.ERROR,
                ):
                    return

    async def get_devices(self) -> list[dict[str, Any]]:
        payload = await self._request(DEVICES_PATH, params={"shadow": "true"}, label="devices")
        return extract_devices(payload)

    async def get_automations(self) -> list[dict[str, Any]]:
        """Fetch the singular Connect automation endpoint without executing actions."""
        payload = await self._request(AUTOMATIONS_PATH, label="automations")
        if not isinstance(payload, dict) or payload.get("err"):
            raise ConnectError("Connect reported an automation inventory error")
        records = payload.get("data")
        if (
            not isinstance(records, list)
            or not all(isinstance(record, dict) for record in records)
            or payload.get("total", len(records)) != len(records)
        ):
            raise ConnectError("Invalid or incomplete automation inventory")
        return records

    async def run_automation(self, identifier: str) -> None:
        """Request a single execution. Connect acknowledges before panels update."""
        if not re.fullmatch(r"[a-zA-Z0-9_-]+", identifier):
            raise ConnectError("Invalid automation identifier")
        result = await self._request(
            f"{AUTOMATIONS_PATH}/{identifier}", post=True, label="automation run"
        )
        if (
            not isinstance(result, dict)
            or result.get("err") is not None
            or not isinstance(result.get("data"), dict)
            or not isinstance(result["data"].get("requestId"), str)
            or not result["data"]["requestId"].strip()
        ):
            raise ConnectError("Automation run was not acknowledged")

    async def set_panel(self, device: dict, action: str, level: int | None = None) -> None:
        actions = panel_actions(device)
        if action not in actions or device.get("online") is not True:
            raise ConnectError("Panel action unavailable")
        if action == "dimming":
            if type(level) is not int or not 1 <= level <= 100:
                raise ConnectError("Invalid dimming level")
        elif level is not None:
            raise ConnectError("Unexpected panel argument")
        command = {
            "id": actions[action],
            "name": action,
            "args": {} if level is None else {"value": level},
        }
        result = await self._request(
            f"{DEVICES_PATH}/{device['id']}/status", command=command, label="panel command"
        )
        if (
            not isinstance(result, dict)
            or result.get("err") is not None
            or result.get("data") != "OK"
        ):
            raise ConnectError("Panel command was not acknowledged")

    async def get_power(self, device: dict) -> float:
        """Return the current reading in watts. Missing samples are not zero."""
        if not is_ac_panel(device):
            raise ConnectError("Invalid power target")
        result = await self._request(
            f"{DEVICES_PATH}/{device['id']}/powerStats",
            params={"interval": "15m", "current": "true"},
            label="power stats",
        )
        if isinstance(result, dict) and result.get("err") is None:
            samples = result.get("data")
            if isinstance(samples, list) and len(samples) == 1 and isinstance(samples[0], dict):
                mw = samples[0].get("instantMW")
                if type(mw) is int and mw >= 0:
                    return mw / 1000
        raise ConnectError("Missing or invalid power sample")
