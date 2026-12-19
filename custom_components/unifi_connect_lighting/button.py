"""Run enabled Connect lighting presets from the matching group device."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import ConnectCoordinator
from .presets import Automation


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator = entry.runtime_data
    inventory = coordinator.automations
    known: set[tuple[str, str]] = set()

    @callback
    def discover_buttons() -> None:
        for group_id in coordinator.groups:
            for identifier in coordinator.group_presets(group_id):
                key = (group_id, identifier)
                if key in known:
                    continue
                known.add(key)
                async_add_entities([RunPreset(coordinator, entry.entry_id, group_id, identifier)])

    entry.async_on_unload(coordinator.async_add_listener(discover_buttons))
    entry.async_on_unload(inventory.async_add_listener(discover_buttons))
    discover_buttons()


class RunPreset(CoordinatorEntity[ConnectCoordinator], ButtonEntity):
    """Execute one preset only while it still targets this group's panels."""

    _attr_has_entity_name = True
    _attr_icon = "mdi:play-circle-outline"

    def __init__(
        self, coordinator: ConnectCoordinator, entry_id: str, group_id: str, identifier: str
    ) -> None:
        super().__init__(coordinator)
        self._group_id = group_id
        self._identifier = identifier
        self._name = self._item.name
        key = f"{entry_id}_group:{group_id}"
        self._attr_unique_id = f"{key}_run:{identifier}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, key)},
            name=coordinator.groups[group_id].name,
            manufacturer="Ubiquiti",
            model="Connect lighting group",
        )

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(
            self.coordinator.automations.async_add_listener(self.async_write_ha_state)
        )

    @property
    def _item(self) -> Automation | None:
        return (self.coordinator.automations.data or {}).get(self._identifier)

    @property
    def name(self) -> str:
        item = self._item
        return f"Run {item.name if item else self._name}"

    @property
    def available(self) -> bool:
        return (
            super().available
            and self.coordinator.group_online(self._group_id)
            and self._identifier in self.coordinator.group_presets(self._group_id)
        )

    async def async_press(self) -> None:
        await self.coordinator.run_preset(self._group_id, self._identifier)
