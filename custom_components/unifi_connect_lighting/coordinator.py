"""Refresh panel discovery information."""

from __future__ import annotations

import asyncio
import logging
from datetime import timedelta
from typing import Any

import aiohttp
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed, HomeAssistantError
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import AuthenticationError, ConnectClient, ConnectError
from .const import DEFAULT_SCAN_INTERVAL, DOMAIN
from .models import LightingGroup, is_ac_panel, lighting_groups, panel_state
from .presets import Automation, discover, preset_options

_LOGGER = logging.getLogger(__name__)


def _apply_state(device: dict, on: bool, level: int) -> None:
    shadow = device.get("shadow")
    if not isinstance(shadow, dict):
        shadow = device["shadow"] = {}
    shadow.update(o=on, v=level)


class AutomationCoordinator(DataUpdateCoordinator[dict[str, Automation]]):
    """Keep optional automation permissions and failures independent of lights."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, client: ConnectClient) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN} automations",
            update_interval=timedelta(minutes=5),
        )
        self.client = client

    async def _async_update_data(self) -> dict[str, Automation]:
        try:
            return discover(await self.client.get_automations())
        except ConnectError as err:
            raise UpdateFailed(str(err)) from err


class ConnectCoordinator(DataUpdateCoordinator[list[dict[str, Any]]]):
    """Fetch device inventory through one isolated login session."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, client: ConnectClient) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=timedelta(seconds=DEFAULT_SCAN_INTERVAL),
        )
        self.client = client
        self.automations = AutomationCoordinator(hass, entry, client)
        self.groups: dict[str, LightingGroup] = {}
        # A panel can receive commands directly or through several groups.
        self.command_lock = asyncio.Lock()
        self.websocket_panel_updates = 0
        self._during_refresh: dict[str, tuple[bool, int]] | None = None

    def group_presets(self, group_id: str) -> dict[str, Automation]:
        """Enabled presets for exactly the supported group members."""
        group = self.groups.get(group_id)
        if not self.last_update_success or not self.automations.last_update_success or not group:
            return {}
        return {
            identifier: item
            for identifier, item in (self.automations.data or {}).items()
            if item.enabled and item.targets.keys() == group.panels.keys()
        }

    def group_online(self, group_id: str) -> bool:
        group = self.groups.get(group_id)
        return bool(group and all(panel.get("online") is True for panel in group.panels.values()))

    async def run_option(self, group_id: str, option: str) -> None:
        """Resolve an explicit selector or light effect request before revalidation."""
        identifier = preset_options(self.group_presets(group_id)).get(option)
        if identifier is None:
            raise HomeAssistantError("Preset unavailable. Check the group in Connect.")
        await self.run_preset(group_id, identifier, option=option)

    async def run_preset(
        self, group_id: str, identifier: str, *, option: str | None = None
    ) -> None:
        """Revalidate before a single request from any group control."""
        expected = self.group_presets(group_id).get(identifier)
        async with self.command_lock:
            await self.async_refresh()
            await self.automations.async_refresh()
            current = self.group_presets(group_id)
            if (
                expected is None
                or not self.group_online(group_id)
                or current.get(identifier) != expected
                or (option is not None and preset_options(current).get(option) != identifier)
            ):
                raise HomeAssistantError(
                    "Preset changed or unavailable. Check the group in Connect."
                )
            try:
                await self.client.run_automation(identifier)
            except ConnectError as err:
                raise HomeAssistantError(str(err)) from err

    async def listen(self) -> None:
        """Reconnect independently of the regular inventory and authentication checks."""
        delay = 2
        loop = asyncio.get_running_loop()
        while True:
            started = loop.time()
            try:
                await self.client.listen(self._panel_update)
            except (aiohttp.ClientError, ConnectError, OSError, TimeoutError) as err:
                _LOGGER.debug("Connect WebSocket interrupted (%s)", type(err).__name__)
            if loop.time() - started >= 60:
                delay = 2
            await asyncio.sleep(delay)
            delay = min(delay * 2, 60)

    def _panel_update(self, identifier: str, on: bool, level: int) -> None:
        device = self.panel(identifier)
        if not device:
            return
        self.websocket_panel_updates += 1
        if self._during_refresh is not None:
            self._during_refresh[identifier] = (on, level)
        if panel_state(device) == (on, level):
            return
        # Group members share the same inventory records. Preserve the polling deadline.
        _apply_state(device, on, level)
        self.async_update_listeners()

    def panel(self, identifier: str) -> dict[str, Any]:
        """Resolve against the latest inventory before each operation."""
        if self.last_update_success:
            for device in self.data or []:
                if device.get("id") == identifier and is_ac_panel(device):
                    return device
        return {}

    async def _async_update_data(self) -> list[dict[str, Any]]:
        self._during_refresh = {}
        try:
            devices = await self.client.get_devices()
            for device in devices:
                if is_ac_panel(device) and device["id"] in self._during_refresh:
                    on, level = self._during_refresh[device["id"]]
                    _apply_state(device, on, level)
            self.groups = lighting_groups(devices)
            return devices
        except AuthenticationError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except ConnectError as err:
            raise UpdateFailed(str(err)) from err
        finally:
            self._during_refresh = None


def panel_info(entry_id: str, device: dict) -> DeviceInfo:
    return DeviceInfo(
        identifiers={(DOMAIN, f"{entry_id}_{device['id']}")},
        name=device.get("name") or "UniFi LED panel",
        manufacturer="Ubiquiti",
        model="ULED-AC",
    )
