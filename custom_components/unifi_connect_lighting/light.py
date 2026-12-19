"""Connect lighting groups and individual ULED-AC panels."""

from homeassistant.components.light import (
    ATTR_BRIGHTNESS,
    ATTR_EFFECT,
    ColorMode,
    LightEntity,
    LightEntityFeature,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .api import ConnectError
from .const import DOMAIN
from .coordinator import ConnectCoordinator, panel_info
from .models import panel_actions, panel_state
from .presets import CUSTOM, MULTIPLE, matching_option, preset_options


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator = entry.runtime_data
    async_add_entities(
        PanelLight(coordinator, entry.entry_id, device)
        for device in coordinator.data
        if panel_actions(device)
    )
    known: dict[str, str] = {}

    @callback
    def discover_groups() -> None:
        for identifier, group in coordinator.groups.items():
            key = f"{entry.entry_id}_group:{identifier}"
            if identifier not in known:
                async_add_entities([GroupLight(coordinator, identifier, key, group.name)])
            elif known[identifier] != group.name:
                registry = dr.async_get(hass)
                device = registry.async_get_device(identifiers={(DOMAIN, key)})
                if device:
                    registry.async_update_device(device.id, name=group.name)
            known[identifier] = group.name

    entry.async_on_unload(coordinator.async_add_listener(discover_groups))
    discover_groups()


class ConnectLight(CoordinatorEntity[ConnectCoordinator], LightEntity):
    """Use the same confirmed panel operations for one or more lights."""

    _attr_has_entity_name = True
    _attr_name = None
    _attr_supported_color_modes = {ColorMode.BRIGHTNESS}
    _attr_color_mode = ColorMode.BRIGHTNESS

    def _members(self) -> list[dict]:
        raise NotImplementedError

    def _targets(self) -> list[tuple[dict, bool, int]]:
        if not self.coordinator.last_update_success:
            return []
        targets = []
        for device in self._members():
            state = panel_state(device)
            if state and device.get("online") is True and panel_actions(device):
                targets.append((device, *state))
        return targets

    @property
    def available(self) -> bool:
        return super().available and bool(self._targets())

    @property
    def is_on(self) -> bool | None:
        targets = self._targets()
        return any(on for _, on, _ in targets) if targets else None

    @property
    def brightness(self) -> int | None:
        targets = self._targets()
        if not targets:
            return None
        levels = [level for _, on, level in targets if on] or [level for _, _, level in targets]
        return (sum(levels) * 255 + 50 * len(levels)) // (100 * len(levels))

    async def async_turn_on(self, **kwargs) -> None:
        brightness = kwargs.get(ATTR_BRIGHTNESS)
        await self._set(brightness != 0, brightness)

    async def async_turn_off(self, **kwargs) -> None:
        await self._set(False, None)

    async def _set(self, on: bool, brightness: int | None) -> None:
        async with self.coordinator.command_lock:
            targets = self._targets()
            if not targets:
                raise HomeAssistantError("No panels available")
            send = self.coordinator.client.set_panel
            try:
                for device, was_on, _ in targets:
                    if not on:
                        await send(device, "off")
                        continue
                    if not was_on or brightness is None:
                        await send(device, "on")
                    if brightness is not None:
                        level = max(1, (brightness * 100 + 127) // 255)
                        await send(device, "dimming", level)
            except ConnectError as err:
                raise HomeAssistantError(str(err)) from err
            finally:
                # Read back once, even if only part of a sequence succeeded.
                await self.coordinator.async_refresh()


class PanelLight(ConnectLight):
    """Independent control of one panel."""

    def __init__(self, coordinator: ConnectCoordinator, entry_id: str, device: dict) -> None:
        super().__init__(coordinator)
        self._id = device["id"]
        self._attr_unique_id = f"{entry_id}_{self._id}_light"
        self._attr_device_info = panel_info(entry_id, device)

    def _members(self) -> list[dict]:
        return [self.coordinator.panel(self._id)]


class GroupLight(ConnectLight):
    """One HomeKit-compatible light per Connect group, independent of panel entities."""

    def __init__(
        self, coordinator: ConnectCoordinator, identifier: str, key: str, name: str
    ) -> None:
        super().__init__(coordinator)
        self._id = identifier
        self._attr_unique_id = f"{key}_light"
        self._attr_device_info = dr.DeviceInfo(
            identifiers={(DOMAIN, key)},
            name=name,
            manufacturer="Ubiquiti",
            model="Connect lighting group",
        )

    def _members(self) -> list[dict]:
        group = self.coordinator.groups.get(self._id)
        return list(group.panels.values()) if group else []

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(
            self.coordinator.automations.async_add_listener(self._handle_coordinator_update)
        )
        self._enable_effects()

    @callback
    def _handle_coordinator_update(self) -> None:
        self._enable_effects()
        super()._handle_coordinator_update()

    def _enable_effects(self) -> None:
        # Keep the capability after discovery. Otherwise HA strips a stale effect
        # request during inventory loss and sends a plain turn_on instead.
        if self.coordinator.group_presets(self._id):
            self._attr_supported_features = LightEntityFeature.EFFECT

    @property
    def effect_list(self) -> list[str]:
        return list(preset_options(self.coordinator.group_presets(self._id)))

    @property
    def effect(self) -> str | None:
        label = matching_option(
            self.coordinator.groups.get(self._id), self.coordinator.group_presets(self._id)
        )
        return None if label in (CUSTOM, MULTIPLE) else label

    async def async_turn_on(self, **kwargs) -> None:
        if ATTR_EFFECT in kwargs:
            await self.coordinator.run_option(self._id, kwargs[ATTR_EFFECT])
            return
        await super().async_turn_on(**kwargs)
