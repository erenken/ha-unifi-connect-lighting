"""Exercise the actual HA config flow and entity lifecycle against mocked Connect."""

import asyncio
import json
from copy import deepcopy
from pathlib import Path
from unittest.mock import call, patch

import pytest
from awesomeversion import AwesomeVersion
from homeassistant import config_entries
from homeassistant.const import STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from packaging.version import Version
from pytest_homeassistant.common import MockConfigEntry

from custom_components.unifi_connect_lighting.api import (
    AuthenticationError,
    ConnectClient,
    ConnectError,
    ConnectPermissionError,
    ConsoleCertificateError,
    ConsoleRedirectError,
)
from custom_components.unifi_connect_lighting.const import DOMAIN
from custom_components.unifi_connect_lighting.diagnostics import async_get_config_entry_diagnostics

DATA = {
    "host": "https://console.example",
    "username": "test-user",
    "password": "not-a-real-secret",
    "verify_ssl": True,
}
DEVICES = [
    {"type": {"name": "ULED-AC", "platform": "ULP3AC"}},
    {"type": {"name": "UDIM-AC", "platform": "ULD3AC"}},
]
GET_DEVICES = "custom_components.unifi_connect_lighting.api.ConnectClient.get_devices"


@pytest.fixture(autouse=True)
def automation_inventory():
    with patch.object(ConnectClient, "get_automations", return_value=[]) as inventory:
        yield inventory


@pytest.fixture(autouse=True)
def power_reading():
    with patch.object(ConnectClient, "get_power", return_value=12.345) as power:
        yield power


@pytest.fixture(autouse=True)
def socket_listener():
    """Keep all lifecycle tests offline, including background tasks."""

    async def wait_for_unload(update):
        await asyncio.Event().wait()

    with patch.object(ConnectClient, "listen", side_effect=wait_for_unload) as listener:
        yield listener


async def test_socket_group_updates(hass: HomeAssistant, socket_listener) -> None:
    fixture = Path(__file__).parents[1] / "fixtures" / "connect_inventory.json"
    devices = json.loads(fixture.read_text(encoding="utf-8"))["data"]
    devices.append(dict(deepcopy(devices[0]), id="panel-2"))
    entry = MockConfigEntry(domain=DOMAIN, data=DATA, unique_id=DATA["host"])
    entry.add_to_hass(hass)
    with patch(GET_DEVICES, return_value=devices) as inventory:
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        group = er.async_get(hass).async_get_entity_id(
            "light", DOMAIN, f"{entry.entry_id}_group:group-1_light"
        )
        socket_listener.assert_awaited_once()
        update = socket_listener.await_args.args[0]
        update("unknown", False, 12)
        update("panel-1", False, 42)
        assert hass.states.get(group).state == "on"
        update("panel-2", False, 42)
        assert hass.states.get(group).state == "off"
        for identifier in ("panel-1", "panel-2"):
            update(identifier, True, 12)
        assert hass.states.get(group).state == "on"
        assert hass.states.get(group).attributes["brightness"] == 31
        assert devices[0]["shadow"]["locating"] is False
        report = await async_get_config_entry_diagnostics(hass, entry)
        assert report["websocket_panel_updates"] == 4
        inventory.assert_awaited_once()

        async def overlapping_poll():
            stale = deepcopy(devices)
            update("panel-1", True, 100)
            update("panel-2", True, 100)
            return stale

        inventory.side_effect = overlapping_poll
        await entry.runtime_data.async_refresh()
        assert hass.states.get(group).attributes["brightness"] == 255
        assert await hass.config_entries.async_unload(entry.entry_id)


def test_release_version_order():
    """Both HA and Python must order the supported channels consistently."""
    versions = ["0.1.0-alpha.1", "0.1.0-alpha.10", "0.1.0-beta.1", "0.1.0-rc.1", "0.1.0"]
    for parser in (AwesomeVersion, Version):
        parsed = list(map(parser, versions))
        assert all(left < right for left, right in zip(parsed, parsed[1:]))


@pytest.mark.parametrize(
    ("host", "verify", "origin"),
    [
        ("console.example", True, "https://console.example"),
        ("http://console.example:8080/", True, "http://console.example:8080"),
        ("https://console.example", False, "https://console.example"),
    ],
)
async def test_config_flow(hass: HomeAssistant, host: str, verify: bool, origin: str) -> None:
    """Validate the UI flow without real credentials or a console."""
    with patch(GET_DEVICES, return_value=DEVICES):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_USER}
        )
        assert result["type"] == FlowResultType.FORM
        data = {**DATA, "host": host, "verify_ssl": verify}
        result = await hass.config_entries.flow.async_configure(result["flow_id"], data)
        await hass.async_block_till_done()
    assert result["type"] == FlowResultType.CREATE_ENTRY
    assert result["data"]["host"] == origin
    assert result["data"]["verify_ssl"] is verify


@pytest.mark.parametrize(
    ("error", "message"),
    [
        (AuthenticationError("rejected"), "invalid_auth"),
        (ConsoleRedirectError("redirect"), "console_redirect"),
        (ConsoleCertificateError("untrusted"), "certificate_error"),
    ],
)
async def test_setup_errors(hass: HomeAssistant, error: Exception, message: str) -> None:
    """Give specific feedback without creating a config entry."""
    with patch(GET_DEVICES, side_effect=error):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_USER}
        )
        result = await hass.config_entries.flow.async_configure(result["flow_id"], DATA)
    assert result["type"] == FlowResultType.FORM
    assert result["errors"] == {"base": message}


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


async def test_dimmer_connectivity(hass: HomeAssistant) -> None:
    """Register the wall dimmer as a device and track inventory changes."""
    fixture = Path(__file__).parents[1] / "fixtures" / "connect_inventory.json"
    devices = json.loads(fixture.read_text(encoding="utf-8"))["data"]
    dimmer = devices[1]
    entry = MockConfigEntry(domain=DOMAIN, data=DATA, unique_id=DATA["host"])
    entry.add_to_hass(hass)
    with patch(GET_DEVICES, return_value=devices), patch.object(ConnectClient, "set_panel") as send:
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        [entity_id] = hass.states.async_entity_ids("binary_sensor")
        entity = er.async_get(hass).async_get(entity_id)
        device = dr.async_get(hass).async_get(entity.device_id)
        assert device.model == "UDIM-AC"
        assert device.name == "Test dimmer"
        assert hass.states.get(entity_id).state == "on"
        assert hass.states.get(entity_id).attributes["device_class"] == "connectivity"
        assert not hass.states.async_entity_ids("switch")
        for online, expected in [(False, "off"), ("false", STATE_UNAVAILABLE), (True, "on")]:
            dimmer["online"] = online
            await entry.runtime_data.async_refresh()
            assert hass.states.get(entity_id).state == expected
        devices.remove(dimmer)
        await entry.runtime_data.async_refresh()
        assert hass.states.get(entity_id).state == STATE_UNAVAILABLE
        devices.extend([dimmer, dict(dimmer, id="dimmer-2", name="Second dimmer")])
        await entry.runtime_data.async_refresh()
        await hass.async_block_till_done()
        assert hass.states.get(entity_id).state == "on"
        assert len(hass.states.async_entity_ids("binary_sensor")) == 2
        send.assert_not_awaited()
        assert await hass.config_entries.async_unload(entry.entry_id)


async def test_automation_discovery(hass: HomeAssistant, automation_inventory, socket_listener):
    """Inventory failure must not take down lighting. Discovery issues no writes."""
    fixtures = Path(__file__).parents[1] / "fixtures"
    devices = json.loads((fixtures / "connect_inventory.json").read_text(encoding="utf-8"))["data"]
    devices.append(dict(deepcopy(devices[0]), id="panel-2"))
    records = json.loads((fixtures / "automations.json").read_text(encoding="utf-8"))["data"]
    automation_inventory.side_effect = ConnectPermissionError("denied")
    entry = MockConfigEntry(domain=DOMAIN, data=DATA, unique_id=DATA["host"])
    entry.add_to_hass(hass)
    registry = er.async_get(hass)
    with patch(GET_DEVICES, return_value=devices), patch.object(ConnectClient, "set_panel") as send:
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        key = f"{entry.entry_id}_group:group-1"
        group = registry.async_get_entity_id("light", DOMAIN, key + "_light")
        count = registry.async_get_entity_id("sensor", DOMAIN, f"{entry.entry_id}_automation_count")
        assert hass.states.get(group).state == "on"
        assert hass.states.get(count).state == STATE_UNAVAILABLE
        automation_inventory.side_effect = None
        automation_inventory.return_value = records
        await entry.runtime_data.automations.async_refresh()
        await hass.async_block_till_done()
        preset = registry.async_get_entity_id("sensor", DOMAIN, key + "_preset")
        assert registry.async_get(preset).device_id == registry.async_get(group).device_id
        assert hass.states.get(count).state == "3"
        assert hass.states.get(count).attributes["automations"][1]["enabled"] is False
        assert hass.states.get(preset).state == "Reading"
        report = await async_get_config_entry_diagnostics(hass, entry)
        assert report["automations_discovered"] == 3
        assert "Reading" not in json.dumps(report)
        update = socket_listener.await_args.args[0]
        update("panel-1", True, 20)
        assert hass.states.get(preset).state == "Custom"
        update("panel-2", True, 25)
        assert hass.states.get(preset).state == "Evening"
        update("panel-1", False, 20)
        update("panel-2", False, 25)
        assert hass.states.get(preset).state == "Lights out"
        devices[-1]["online"] = False
        await entry.runtime_data.async_refresh()
        assert hass.states.get(preset).state == "unknown"
        devices[-1]["online"] = True
        devices[-1]["groups"] = []
        await entry.runtime_data.async_refresh()
        assert hass.states.get(preset).state == STATE_UNAVAILABLE
        devices[-1]["groups"] = deepcopy(devices[0]["groups"])
        await entry.runtime_data.async_refresh()
        assert hass.states.get(preset).state == "Lights out"
        automation_inventory.side_effect = ConnectPermissionError("denied")
        await entry.runtime_data.automations.async_refresh()
        assert hass.states.get(preset).state == STATE_UNAVAILABLE
        assert hass.states.get(group).state == "off"
        assert (await async_get_config_entry_diagnostics(hass, entry))[
            "automations_discovered"
        ] is None
        automation_inventory.side_effect = None
        automation_inventory.return_value = []
        await entry.runtime_data.automations.async_refresh()
        assert hass.states.get(preset).state == STATE_UNAVAILABLE
        assert hass.states.get(count).state == "0"
        send.assert_not_awaited()
        assert await hass.config_entries.async_unload(entry.entry_id)


async def test_group_preset_selector(hass: HomeAssistant, automation_inventory, socket_listener):
    fixtures = Path(__file__).parents[1] / "fixtures"
    devices = json.loads((fixtures / "connect_inventory.json").read_text(encoding="utf-8"))["data"]
    devices.append(dict(deepcopy(devices[0]), id="panel-2"))
    records = json.loads((fixtures / "automations.json").read_text(encoding="utf-8"))["data"]
    entry = MockConfigEntry(domain=DOMAIN, data=DATA, unique_id=DATA["host"])
    entry.add_to_hass(hass)
    registry = er.async_get(hass)
    with (
        patch(GET_DEVICES, return_value=devices),
        patch.object(ConnectClient, "run_automation") as run,
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        assert not hass.states.async_entity_ids("select")
        automation_inventory.return_value = records
        await entry.runtime_data.automations.async_refresh()
        await hass.async_block_till_done()
        key = f"{entry.entry_id}_group:group-1"
        group = registry.async_get_entity_id("light", DOMAIN, key + "_light")
        selector = registry.async_get_entity_id("select", DOMAIN, key + "_preset_select")
        assert registry.async_get(selector).device_id == registry.async_get(group).device_id
        assert hass.states.get(selector).state == "Reading"
        assert hass.states.get(selector).attributes["options"] == ["Evening", "Reading"]
        run.assert_not_awaited()

        async def choose(option):
            await hass.services.async_call(
                "select", "select_option", {"entity_id": selector, "option": option}, blocking=True
            )

        await choose("Evening")
        run.assert_awaited_once_with("preset-c")
        assert hass.states.get(selector).state == "Reading"
        run.reset_mock()
        update = socket_listener.await_args.args[0]
        update("panel-1", True, 20)
        assert hass.states.get(selector).state == "Custom"
        await choose("Custom")
        update("panel-2", True, 25)
        assert hass.states.get(selector).state == "Evening"
        assert "Custom" not in hass.states.get(selector).attributes["options"]
        records.append(dict(records[2], id="preset-d", name="Duplicate"))
        await entry.runtime_data.automations.async_refresh()
        assert hass.states.get(selector).state == "Multiple matches"
        await choose("Multiple matches")
        records[2]["enabled"] = False
        with pytest.raises(HomeAssistantError, match="Preset changed"):
            await choose("Evening")
        assert hass.states.get(selector).state == "Duplicate"
        devices[-1]["online"] = False
        await entry.runtime_data.async_refresh()
        assert hass.states.get(selector).state == STATE_UNAVAILABLE
        devices[-1]["online"] = True
        await entry.runtime_data.async_refresh()
        automation_inventory.return_value = []
        await entry.runtime_data.automations.async_refresh()
        assert hass.states.get(selector).state == STATE_UNAVAILABLE
        automation_inventory.return_value = records
        await entry.runtime_data.automations.async_refresh()
        assert hass.states.get(selector).state == "Duplicate"
        assert len(hass.states.async_entity_ids("select")) == 1
        run.assert_not_awaited()
        assert await hass.config_entries.async_unload(entry.entry_id)


async def test_group_light_effects(hass: HomeAssistant, automation_inventory, socket_listener):
    """Effects run one exact preset and follow observed panel state only."""
    fixtures = Path(__file__).parents[1] / "fixtures"
    devices = json.loads((fixtures / "connect_inventory.json").read_text(encoding="utf-8"))["data"]
    devices.append(dict(deepcopy(devices[0]), id="panel-2"))
    records = json.loads((fixtures / "automations.json").read_text(encoding="utf-8"))["data"]
    entry = MockConfigEntry(domain=DOMAIN, data=DATA, unique_id=DATA["host"])
    entry.add_to_hass(hass)
    with (
        patch(GET_DEVICES, return_value=devices),
        patch.object(ConnectClient, "run_automation") as run,
        patch.object(ConnectClient, "set_panel") as send,
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        group = er.async_get(hass).async_get_entity_id(
            "light", DOMAIN, f"{entry.entry_id}_group:group-1_light"
        )

        def attrs():
            return hass.states.get(group).attributes

        async def turn_on(**kwargs):
            await hass.services.async_call(
                "light", "turn_on", {"entity_id": group, **kwargs}, blocking=True
            )

        assert "effect_list" not in attrs()
        automation_inventory.return_value = records
        await entry.runtime_data.automations.async_refresh()
        assert attrs()["effect_list"] == ["Evening", "Reading"]
        assert attrs()["effect"] == "Reading"
        for light in hass.states.async_entity_ids("light"):
            if light != group:
                assert "effect_list" not in hass.states.get(light).attributes
        await turn_on(effect="Evening", brightness=120)
        run.assert_awaited_once_with("preset-c")
        assert attrs()["effect"] == "Reading"
        run.reset_mock()
        update = socket_listener.await_args.args[0]
        update("panel-1", True, 20)
        assert attrs()["effect"] is None
        update("panel-2", True, 25)
        assert attrs()["effect"] == "Evening"
        devices[-1]["online"] = False
        await entry.runtime_data.async_refresh()
        assert attrs()["effect"] is None
        with pytest.raises(HomeAssistantError, match="unavailable"):
            await turn_on(effect="Reading")
        devices[-1]["online"] = True
        await entry.runtime_data.async_refresh()
        records.append(dict(records[2], id="preset-d", name="Duplicate"))
        records[1]["enabled"] = True
        await entry.runtime_data.automations.async_refresh()
        assert attrs()["effect"] is None
        assert attrs()["effect_list"] == ["Duplicate", "Evening", "Lights out", "Reading"]
        await turn_on(effect="Lights out")
        run.assert_awaited_once_with("preset-b")
        run.reset_mock()
        update("panel-1", False, 20)
        update("panel-2", False, 25)
        assert hass.states.get(group).state == "off"
        assert attrs()["effect"] is None
        assert "Lights out" in attrs()["effect_list"]
        await turn_on(effect="Reading")
        run.assert_awaited_once_with("preset-a")
        run.reset_mock()
        update("panel-1", True, 42)
        update("panel-2", True, 42)
        assert attrs()["effect"] == "Reading"
        records[2]["enabled"] = False
        with pytest.raises(HomeAssistantError, match="Preset changed"):
            await turn_on(effect="Evening")
        with pytest.raises(HomeAssistantError, match="Preset unavailable"):
            await turn_on(effect="Custom")
        automation_inventory.side_effect = ConnectPermissionError("denied")
        await entry.runtime_data.automations.async_refresh()
        assert attrs()["effect_list"] == []
        with pytest.raises(HomeAssistantError, match="Preset unavailable"):
            await turn_on(effect="Reading")
        run.assert_not_awaited()
        send.assert_not_awaited()
        await turn_on(brightness=128)
        assert send.await_count == 2
        assert await hass.config_entries.async_unload(entry.entry_id)


async def test_run_preset(hass: HomeAssistant, automation_inventory):
    fixtures = Path(__file__).parents[1] / "fixtures"
    devices = json.loads((fixtures / "connect_inventory.json").read_text(encoding="utf-8"))["data"]
    devices.append(dict(deepcopy(devices[0]), id="panel-2"))
    records = json.loads((fixtures / "automations.json").read_text(encoding="utf-8"))["data"]
    automation_inventory.return_value = records
    entry = MockConfigEntry(domain=DOMAIN, data=DATA, unique_id=DATA["host"])
    entry.add_to_hass(hass)
    registry = er.async_get(hass)
    with (
        patch(GET_DEVICES, return_value=devices),
        patch.object(ConnectClient, "run_automation") as run,
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        key = f"{entry.entry_id}_group:group-1"
        group = registry.async_get_entity_id("light", DOMAIN, key + "_light")
        button = registry.async_get_entity_id("button", DOMAIN, key + "_run:preset-a")
        assert hass.states.get(group).attributes["effect_list"] == ["Evening", "Reading"]
        assert registry.async_get(button).device_id == registry.async_get(group).device_id
        assert "Run Reading" in hass.states.get(button).attributes["friendly_name"]
        assert len(hass.states.async_entity_ids("button")) == 2
        run.assert_not_awaited()

        async def press():
            await hass.services.async_call("button", "press", {"entity_id": button}, blocking=True)

        await press()
        run.assert_awaited_once_with("preset-a")
        run.reset_mock()
        records[0]["actions"]["devices"][0]["shadow"]["v"] = 60
        with pytest.raises(HomeAssistantError, match="Preset changed"):
            await press()
        run.assert_not_awaited()
        run.side_effect = ConnectPermissionError("denied")
        with pytest.raises(HomeAssistantError, match="denied"):
            await press()
        run.assert_awaited_once_with("preset-a")
        records[0]["actions"]["zones"] = ["other"]
        with pytest.raises(HomeAssistantError, match="unavailable"):
            await press()
        assert hass.states.get(button).state == STATE_UNAVAILABLE
        run.assert_awaited_once_with("preset-a")
        assert await hass.config_entries.async_unload(entry.entry_id)


async def test_connect_groups(hass: HomeAssistant) -> None:
    """Exercise automatic registration, a mixed group and changing membership."""
    fixture = Path(__file__).parents[1] / "fixtures" / "connect_inventory.json"
    devices = json.loads(fixture.read_text(encoding="utf-8"))["data"]
    first = devices[0]
    second = deepcopy(first)
    second.update(id="panel-2", name="Second panel", shadow={"o": False, "v": 90})
    devices.append(second)
    entry = MockConfigEntry(domain=DOMAIN, data=DATA, unique_id=DATA["host"])
    entry.add_to_hass(hass)
    with (
        patch(GET_DEVICES, return_value=devices) as inventory,
        patch.object(ConnectClient, "set_panel") as send,
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        group = er.async_get(hass).async_get_entity_id(
            "light", DOMAIN, f"{entry.entry_id}_group:group-1_light"
        )
        assert hass.states.get(group).attributes["friendly_name"] == "Test room"
        assert hass.states.get(group).state == "on"
        assert hass.states.get(group).attributes["brightness"] == 107
        send.assert_not_awaited()
        inventory.reset_mock()
        await hass.services.async_call(
            "light", "turn_on", {"entity_id": group, "brightness": 128}, blocking=True
        )
        assert send.await_args_list == [
            call(first, "dimming", 50),
            call(second, "on"),
            call(second, "dimming", 50),
        ]
        inventory.assert_awaited_once()
        second["shadow"] = {"o": True, "v": 58}
        await entry.runtime_data.async_refresh()
        assert hass.states.get(group).attributes["brightness"] == 128
        send.reset_mock()
        await hass.services.async_call("light", "turn_off", {"entity_id": group}, blocking=True)
        assert send.await_args_list == [call(first, "off"), call(second, "off")]
        send.reset_mock()
        inventory.reset_mock()
        send.side_effect = [None, ConnectError("Panel command was not acknowledged")]
        with pytest.raises(HomeAssistantError, match="not acknowledged"):
            await hass.services.async_call("light", "turn_off", {"entity_id": group}, blocking=True)
        assert send.await_count == 2
        inventory.assert_awaited_once()
        send.side_effect = None
        first["online"] = False
        second["shadow"]["o"] = False
        await entry.runtime_data.async_refresh()
        assert hass.states.get(group).state == "off"
        send.reset_mock()
        await hass.services.async_call("light", "turn_on", {"entity_id": group}, blocking=True)
        send.assert_awaited_once_with(second, "on")
        second["groups"] = [{"id": "group-2", "name": "Another room"}]
        first["groups"][0]["name"] = "Renamed room"
        await entry.runtime_data.async_refresh()
        await hass.async_block_till_done()
        assert hass.states.get(group).state == STATE_UNAVAILABLE
        assert len(hass.states.async_entity_ids("light")) == 4
        entity = er.async_get(hass).async_get(group)
        assert dr.async_get(hass).async_get(entity.device_id).name == "Renamed room"
        first["online"] = True
        await entry.runtime_data.async_refresh()
        send.reset_mock()
        await hass.services.async_call("light", "turn_off", {"entity_id": group}, blocking=True)
        send.assert_awaited_once_with(first, "off")
        first["groups"] = []
        await entry.runtime_data.async_refresh()
        assert hass.states.get(group).state == STATE_UNAVAILABLE
        assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.parametrize("disable_new", [False, True])
async def test_panel_upgrade(hass: HomeAssistant, disable_new: bool, power_reading) -> None:
    """Only legacy integration-disabled panel entities should change on upgrade."""
    fixture = Path(__file__).parents[1] / "fixtures" / "connect_inventory.json"
    devices = json.loads(fixture.read_text(encoding="utf-8"))["data"]
    devices.append(dict(deepcopy(devices[0]), id="panel-2"))
    entry = MockConfigEntry(domain=DOMAIN, data=DATA, version=1, minor_version=1)
    entry.add_to_hass(hass)
    hass.config_entries.async_update_entry(entry, pref_disable_new_entities=disable_new)
    registry = er.async_get(hass)
    for domain, suffix in (("light", "light"), ("sensor", "power")):
        for panel, reason in (
            ("panel-1", er.RegistryEntryDisabler.INTEGRATION),
            ("panel-2", er.RegistryEntryDisabler.USER),
        ):
            registry.async_get_or_create(
                domain,
                DOMAIN,
                f"{entry.entry_id}_{panel}_{suffix}",
                config_entry=entry,
                disabled_by=reason,
                suggested_object_id=f"{panel}_{suffix}",
            )
    with patch(GET_DEVICES, return_value=devices):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        assert entry.minor_version == 2
        for domain, suffix in (("light", "light"), ("sensor", "power")):
            active = registry.async_get_entity_id(
                domain, DOMAIN, f"{entry.entry_id}_panel-1_{suffix}"
            )
            manual = registry.async_get_entity_id(
                domain, DOMAIN, f"{entry.entry_id}_panel-2_{suffix}"
            )
            assert registry.async_get(active).disabled == disable_new
            assert registry.async_get(manual).disabled_by == er.RegistryEntryDisabler.USER
            assert (hass.states.get(active) is None) == disable_new
        assert power_reading.await_count == int(not disable_new)
        assert await hass.config_entries.async_unload(entry.entry_id)


async def test_panel_defaults(hass: HomeAssistant, power_reading) -> None:
    """Lights and supported power sensors work immediately after setup."""
    fixture = Path(__file__).parents[1] / "fixtures" / "connect_inventory.json"
    devices = json.loads(fixture.read_text(encoding="utf-8"))["data"]
    panel = devices[0]
    entry = MockConfigEntry(domain=DOMAIN, data=DATA, unique_id=DATA["host"])
    entry.add_to_hass(hass)
    registry = er.async_get(hass)
    with (
        patch(GET_DEVICES, return_value=devices),
        patch.object(ConnectClient, "set_panel") as command,
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        light_id = registry.async_get_entity_id("light", DOMAIN, f"{entry.entry_id}_panel-1_light")
        power_id = registry.async_get_entity_id("sensor", DOMAIN, f"{entry.entry_id}_panel-1_power")
        assert light_id and power_id
        for identifier in (light_id, power_id):
            assert not registry.async_get(identifier).disabled
        command.assert_not_awaited()
        power_reading.assert_awaited_once_with(panel)
        assert hass.states.get(power_id).state == "12.345"
        assert hass.states.get(power_id).attributes["unit_of_measurement"] == "W"
        assert hass.states.get(light_id).attributes["brightness"] == 107
        await hass.services.async_call("light", "turn_off", {"entity_id": light_id}, blocking=True)
        command.assert_awaited_once_with(panel, "off")
        # An acknowledged command alone must not flip the reported state.
        assert hass.states.get(light_id).state == "on"
        panel["shadow"]["o"] = False
        await entry.runtime_data.async_refresh()
        assert hass.states.get(light_id).state == "off"
        await hass.services.async_call(
            "light", "turn_on", {"entity_id": light_id, "brightness": 186}, blocking=True
        )
        assert command.await_args_list[-2:] == [call(panel, "on"), call(panel, "dimming", 73)]
        panel["online"] = False
        await entry.runtime_data.async_refresh()
        assert hass.states.get(light_id).state == STATE_UNAVAILABLE
        assert await hass.config_entries.async_unload(entry.entry_id)
