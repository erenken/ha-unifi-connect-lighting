"""Refresh panel discovery information."""

from __future__ import annotations

import logging
from datetime import timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import AuthenticationError, ConnectClient, ConnectError
from .const import DEFAULT_SCAN_INTERVAL, DOMAIN

_LOGGER = logging.getLogger(__name__)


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

    async def _async_update_data(self) -> list[dict[str, Any]]:
        try:
            return await self.client.get_devices()
        except AuthenticationError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except ConnectError as err:
            raise UpdateFailed(str(err)) from err
