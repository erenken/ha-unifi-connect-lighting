"""Inventory counts, group preset matches and panel power readings."""

from __future__ import annotations

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory, UnitOfPower
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .api import ConnectError
from .const import DOMAIN
from .coordinator import AutomationCoordinator, ConnectCoordinator, panel_info
from .models import dimmers, is_ac_panel, panels
from .presets import Automation, matching_preset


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

    coordinator = entry.runtime_data
    inventory = coordinator.automations
    known: set[str] = set()

    @callback
    def discover_presets() -> None:
        if (
            not coordinator.last_update_success
            or not inventory.last_update_success
            or not inventory.data
        ):
            return
        for identifier, group in coordinator.groups.items():
            if identifier not in known and any(
                item.targets.keys() == group.panels.keys() for item in inventory.data.values()
            ):
                known.add(identifier)
                async_add_entities([GroupPreset(coordinator, entry.entry_id, identifier)])

    entry.async_on_unload(coordinator.async_add_listener(discover_presets))
    entry.async_on_unload(inventory.async_add_listener(discover_presets))
    async_add_entities([AutomationCount(inventory, entry.entry_id)])
    entry.async_create_background_task(
        hass, inventory.async_refresh(), "Discover Connect automations"
    )


class AutomationCount(CoordinatorEntity[AutomationCoordinator], SensorEntity):
    """List local automation metadata without publishing a control."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_name = "UniFi Connect lighting automations discovered"
    _attr_icon = "mdi:robot"

    def __init__(self, coordinator: AutomationCoordinator, entry_id: str) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{entry_id}_automation_count"

    @property
    def native_value(self) -> int | None:
        return len(self.coordinator.data) if self.coordinator.data is not None else None

    @property
    def extra_state_attributes(self) -> dict:
        return {
            "automations": [
                {"name": item.name, "enabled": item.enabled}
                for item in (self.coordinator.data or {}).values()
            ]
        }


class GroupPreset(CoordinatorEntity[ConnectCoordinator], SensorEntity):
    """Compare observed light levels with presets targeting this exact group."""

    _attr_has_entity_name = True
    _attr_name = "Matching preset"
    _attr_icon = "mdi:palette"

    def __init__(self, coordinator: ConnectCoordinator, entry_id: str, identifier: str) -> None:
        super().__init__(coordinator)
        self._id = identifier
        key = f"{entry_id}_group:{identifier}"
        self._attr_unique_id = f"{key}_preset"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, key)},
            name=coordinator.groups[identifier].name,
            manufacturer="Ubiquiti",
            model="Connect lighting group",
        )

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(
            self.coordinator.automations.async_add_listener(self.async_write_ha_state)
        )

    @property
    def _presets(self) -> list[Automation]:
        group = self.coordinator.groups.get(self._id)
        inventory = self.coordinator.automations
        if not group or not inventory.last_update_success or not inventory.data:
            return []
        return [
            item for item in inventory.data.values() if item.targets.keys() == group.panels.keys()
        ]

    @property
    def available(self) -> bool:
        return super().available and bool(self._presets)

    @property
    def native_value(self) -> str | None:
        group = self.coordinator.groups.get(self._id)
        presets = self._presets
        return matching_preset(group, presets) if group and presets else None

    @property
    def extra_state_attributes(self) -> dict:
        return {"presets": [item.name for item in self._presets]}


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
