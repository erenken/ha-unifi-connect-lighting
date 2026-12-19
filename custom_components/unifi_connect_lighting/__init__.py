"""UniFi Connect Lighting: initial read-only device discovery."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from homeassistant.config_entries import ConfigEntry
    from homeassistant.core import HomeAssistant


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Create an isolated session and initialize the discovery coordinator."""
    import aiohttp
    from homeassistant.const import CONF_HOST, CONF_PASSWORD, CONF_USERNAME, Platform
    from homeassistant.helpers.aiohttp_client import async_create_clientsession

    from .api import ConnectClient
    from .const import CONF_VERIFY_SSL
    from .coordinator import ConnectCoordinator

    verify = entry.data[CONF_VERIFY_SSL]
    session = async_create_clientsession(
        hass,
        verify_ssl=verify,
        cookie_jar=aiohttp.CookieJar(unsafe=True),
        trust_env=False,
    )
    client = ConnectClient(
        session,
        entry.data[CONF_HOST],
        entry.data[CONF_USERNAME],
        entry.data[CONF_PASSWORD],
        verify_ssl=verify,
    )
    coordinator = ConnectCoordinator(hass, entry, client)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, [Platform.SENSOR])
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload entities; HA's entry cleanup detaches the session."""
    from homeassistant.const import Platform

    return await hass.config_entries.async_unload_platforms(entry, [Platform.SENSOR])
