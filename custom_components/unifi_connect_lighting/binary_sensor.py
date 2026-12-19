"""Report the UDIM-AC connection to Connect independently of panel state."""

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import ConnectCoordinator


def _ac_dimmers(coordinator: ConnectCoordinator) -> dict[str, dict]:
    result = {}
    for device in coordinator.data or []:
        product = device.get("type")
        identifier = device.get("id")
        if (
            isinstance(product, dict)
            and product.get("name") == "UDIM-AC"
            and product.get("platform") == "ULD3AC"
            and isinstance(identifier, str)
            and identifier
        ):
            result[identifier] = device
    return result


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator = entry.runtime_data
    known: set[str] = set()

    @callback
    def discover() -> None:
        for identifier, device in _ac_dimmers(coordinator).items():
            if identifier not in known:
                known.add(identifier)
                async_add_entities([DimmerConnectivity(coordinator, entry.entry_id, device)])

    entry.async_on_unload(coordinator.async_add_listener(discover))
    discover()


class DimmerConnectivity(CoordinatorEntity[ConnectCoordinator], BinarySensorEntity):
    """An offline dimmer is disconnected. Missing inventory means unavailable."""

    _attr_has_entity_name = True
    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: ConnectCoordinator, entry_id: str, device: dict) -> None:
        super().__init__(coordinator)
        self._id = device["id"]
        key = f"{entry_id}_{self._id}"
        self._attr_unique_id = f"{key}_connectivity"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, key)},
            name=device.get("name") or "UniFi dimmer",
            manufacturer="Ubiquiti",
            model="UDIM-AC",
        )

    @property
    def available(self) -> bool:
        return super().available and self.is_on is not None

    @property
    def is_on(self) -> bool | None:
        online = _ac_dimmers(self.coordinator).get(self._id, {}).get("online")
        return online if isinstance(online, bool) else None
