"""Choose a Connect preset and reflect actual panel settings."""

from __future__ import annotations

from dataclasses import replace

from homeassistant.components.select import SelectEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import ConnectCoordinator
from .presets import CUSTOM, MULTIPLE, matching_preset, preset_options


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator = entry.runtime_data
    known: set[str] = set()

    @callback
    def discover_selectors() -> None:
        for group_id in coordinator.groups:
            if group_id not in known and coordinator.group_presets(group_id):
                known.add(group_id)
                async_add_entities([GroupPresetSelect(coordinator, entry.entry_id, group_id)])

    entry.async_on_unload(coordinator.async_add_listener(discover_selectors))
    entry.async_on_unload(coordinator.automations.async_add_listener(discover_selectors))
    discover_selectors()


class GroupPresetSelect(CoordinatorEntity[ConnectCoordinator], SelectEntity):
    """Only explicit selections run presets. State comes from the panels."""

    _attr_has_entity_name = True
    _attr_name = "Lighting preset"
    _attr_icon = "mdi:palette-outline"

    def __init__(self, coordinator: ConnectCoordinator, entry_id: str, group_id: str) -> None:
        super().__init__(coordinator)
        self._group_id = group_id
        key = f"{entry_id}_group:{group_id}"
        self._attr_unique_id = f"{key}_preset_select"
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
    def available(self) -> bool:
        return (
            super().available
            and self.coordinator.group_online(self._group_id)
            and bool(self.coordinator.group_presets(self._group_id))
        )

    @property
    def current_option(self) -> str | None:
        group = self.coordinator.groups.get(self._group_id)
        presets = self.coordinator.group_presets(self._group_id)
        if not group or not presets:
            return None
        labeled = [
            replace(presets[identifier], name=label)
            for label, identifier in preset_options(presets).items()
        ]
        return matching_preset(group, labeled)

    @property
    def options(self) -> list[str]:
        options = list(preset_options(self.coordinator.group_presets(self._group_id)))
        # HA requires the displayed state to be a valid option.
        current = self.current_option
        if current in (CUSTOM, MULTIPLE):
            options.append(current)
        return options

    async def async_select_option(self, option: str) -> None:
        if option in (CUSTOM, MULTIPLE) and option == self.current_option:
            return
        identifier = preset_options(self.coordinator.group_presets(self._group_id)).get(option)
        if identifier is None:
            raise HomeAssistantError("Preset unavailable. Check the group in Connect.")
        await self.coordinator.run_preset(self._group_id, identifier, option=option)
