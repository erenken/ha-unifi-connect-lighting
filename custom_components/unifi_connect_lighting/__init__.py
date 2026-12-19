"""UniFi Connect Lighting discovery and control."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from homeassistant.config_entries import ConfigEntry
    from homeassistant.core import HomeAssistant

PLATFORMS = ("sensor", "light", "binary_sensor", "button", "select")


async def async_migrate_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Lift the original panel opt-in once, preserving explicit registry choices."""
    from homeassistant.helpers import entity_registry as er

    if entry.version != 1:
        return False
    if entry.minor_version < 2:
        if not entry.pref_disable_new_entities:
            registry = er.async_get(hass)
            for entity in er.async_entries_for_config_entry(registry, entry.entry_id):
                if entity.disabled_by != er.RegistryEntryDisabler.INTEGRATION:
                    continue
                # Panel IDs are URL segments. Group IDs use a separate group: prefix.
                if re.fullmatch(
                    rf"{re.escape(entry.entry_id)}_[A-Za-z0-9_-]+_(light|power)", entity.unique_id
                ):
                    registry.async_update_entity(entity.entity_id, disabled_by=None)
        hass.config_entries.async_update_entry(entry, minor_version=2)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Create an isolated session and initialize the discovery coordinator."""
    import aiohttp
    from homeassistant.const import CONF_HOST, CONF_PASSWORD, CONF_USERNAME
    from homeassistant.helpers.aiohttp_client import async_create_clientsession

    from .api import ConnectClient, reject_socket_redirects
    from .const import CONF_VERIFY_SSL
    from .coordinator import ConnectCoordinator

    verify = entry.data.get(CONF_VERIFY_SSL, True)
    session = async_create_clientsession(
        hass,
        verify_ssl=verify,
        cookie_jar=aiohttp.CookieJar(unsafe=True),
        trust_env=False,
        trace_configs=[reject_socket_redirects()],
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
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_create_background_task(hass, coordinator.listen(), "Connect panel updates")
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload entities; HA's entry cleanup detaches the session."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
