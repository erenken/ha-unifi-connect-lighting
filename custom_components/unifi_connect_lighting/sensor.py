"""Inventory counts and optional current power readings."""

from __future__ import annotations

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory, UnitOfPower
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .api import ConnectError
from .coordinator import ConnectCoordinator, panel_info
from .models import dimmers, is_ac_panel, panels


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Only enabled power entities issue additional requests."""
    async_add_entities(
        [
            InventoryCount(entry.runtime_data, entry.entry_id, "panels"),
            InventoryCount(entry.runtime_data, entry.entry_id, "dimmers"),
        ]
    )
    for device in entry.runtime_data.data:
        flags = device.get("featureFlags")
        if (
            is_ac_panel(device)
            and isinstance(flags, dict)
            and flags.get("powerInsightSupported") is True
        ):
            async_add_entities([PanelPower(entry.runtime_data, entry.entry_id, device)])


class PanelPower(SensorEntity):
    """Poll the current power sample independently from light availability."""

    _attr_has_entity_name = True
    _attr_name = "Power"
    _attr_device_class = SensorDeviceClass.POWER
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = UnitOfPower.WATT
    _attr_available = False

    def __init__(self, coordinator: ConnectCoordinator, entry_id: str, device: dict) -> None:
        self._coordinator = coordinator
        self._id = device["id"]
        self._attr_unique_id = f"{entry_id}_{self._id}_power"
        self._attr_device_info = panel_info(entry_id, device)

    async def async_added_to_hass(self) -> None:
        # update_before_add would poll even when the registry disables this entity.
        await super().async_added_to_hass()
        await self.async_update()

    async def async_update(self) -> None:
        device = self._coordinator.panel(self._id)
        self._attr_available = False
        self._attr_native_value = None
        if device.get("online") is not True:
            return
        try:
            self._attr_native_value = await self._coordinator.client.get_power(device)
        except ConnectError:
            return
        self._attr_available = True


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
