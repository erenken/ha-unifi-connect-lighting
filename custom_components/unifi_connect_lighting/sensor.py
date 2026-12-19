"""Read-only diagnostic entities; no unsupported controls are registered."""

from __future__ import annotations

from homeassistant.components.sensor import SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .coordinator import ConnectCoordinator
from .models import dimmers, panels


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Expose discovery counts, not unsupported lighting controls."""
    async_add_entities(
        [
            InventoryCount(entry.runtime_data, entry.entry_id, "panels"),
            InventoryCount(entry.runtime_data, entry.entry_id, "dimmers"),
        ]
    )


class InventoryCount(CoordinatorEntity[ConnectCoordinator], SensorEntity):
    """Count candidate panel or physical dimmer records."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: ConnectCoordinator, entry_id: str, kind: str) -> None:
        super().__init__(coordinator)
        self._kind = kind
        self._attr_name = f"UniFi Connect lighting {kind} discovered"
        self._attr_unique_id = f"{entry_id}_candidate_{kind}_count"
        self._attr_icon = "mdi:light-recessed" if kind == "panels" else "mdi:light-switch"

    @property
    def native_value(self) -> int:
        count = panels if self._kind == "panels" else dimmers
        return len(count(self.coordinator.data or []))
