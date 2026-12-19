"""Exercise the actual HA config flow and entity lifecycle against mocked Connect."""

from unittest.mock import patch

from homeassistant import config_entries
from homeassistant.const import STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant.common import MockConfigEntry

from custom_components.unifi_connect_lighting.api import AuthenticationError
from custom_components.unifi_connect_lighting.const import DOMAIN

DATA = {
    "host": "https://console.example",
    "username": "test-user",
    "password": "not-a-real-secret",
    "verify_ssl": True,
}
DEVICES = [{"type": {"platform": "ULED-AC"}}, {"type": {"platform": "UDIM-AC"}}]
GET_DEVICES = "custom_components.unifi_connect_lighting.api.ConnectClient.get_devices"


async def test_config_flow(hass: HomeAssistant) -> None:
    """Validate the UI flow without real credentials or a console."""
    with patch(GET_DEVICES, return_value=DEVICES):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_USER}
        )
        assert result["type"] == FlowResultType.FORM
        result = await hass.config_entries.flow.async_configure(result["flow_id"], DATA)
        await hass.async_block_till_done()
    assert result["type"] == FlowResultType.CREATE_ENTRY


async def test_invalid_credentials(hass: HomeAssistant) -> None:
    """Authentication errors must not create an integration."""
    with patch(GET_DEVICES, side_effect=AuthenticationError("rejected")):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_USER}
        )
        result = await hass.config_entries.flow.async_configure(result["flow_id"], DATA)
    assert result["type"] == FlowResultType.FORM
    assert result["errors"] == {"base": "invalid_auth"}


async def test_setup_discovery_and_unload(hass: HomeAssistant) -> None:
    """Expose the two counts, never unsupported light entities."""
    entry = MockConfigEntry(domain=DOMAIN, data=DATA, unique_id=DATA["host"])
    entry.add_to_hass(hass)
    with patch(GET_DEVICES, return_value=DEVICES):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        assert hass.states.get("sensor.unifi_connect_lighting_panels_discovered").state == "1"
        assert hass.states.get("sensor.unifi_connect_lighting_dimmers_discovered").state == "1"
        assert not hass.states.async_entity_ids("light")
        assert await hass.config_entries.async_unload(entry.entry_id)
        await hass.async_block_till_done()
    # Home Assistant retains registry entries in a restored/unavailable state.
    for entity_id in (
        "sensor.unifi_connect_lighting_panels_discovered",
        "sensor.unifi_connect_lighting_dimmers_discovered",
    ):
        state = hass.states.get(entity_id)
        assert state is not None
        assert state.state == STATE_UNAVAILABLE
        assert state.attributes.get("restored") is True
