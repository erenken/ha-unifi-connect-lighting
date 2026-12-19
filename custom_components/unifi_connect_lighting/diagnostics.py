"""Return a restricted, shareable diagnostic view; never config entry data."""

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .models import diagnostic_summary


async def async_get_config_entry_diagnostics(hass: HomeAssistant, entry: ConfigEntry):
    """Provide the shape of panel records without returning credentials."""
    coordinator = entry.runtime_data
    inventory = coordinator.automations
    return {
        **diagnostic_summary(coordinator.data or []),
        "automations_discovered": len(inventory.data)
        if inventory.last_update_success and inventory.data is not None
        else None,
        "websocket_panel_updates": coordinator.websocket_panel_updates,
    }
