"""Return a restricted, shareable diagnostic view; never config entry data."""

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .models import diagnostic_summary


async def async_get_config_entry_diagnostics(hass: HomeAssistant, entry: ConfigEntry):
    """Provide the shape of panel records without returning credentials."""
    coordinator = entry.runtime_data
    return {
        **diagnostic_summary(coordinator.data or []),
        "websocket_panel_updates": coordinator.websocket_panel_updates,
    }
