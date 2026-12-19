"""Connect automation metadata and exact lighting preset matching."""

from __future__ import annotations

from dataclasses import dataclass

from .models import LightingGroup, panel_state


@dataclass(frozen=True)
class Automation:
    name: str
    enabled: bool
    targets: dict[str, tuple[bool, int | None]]


def _targets(actions: object) -> dict[str, tuple[bool, int | None]]:
    """Only interpret the captured panel-only action format."""
    if (
        not isinstance(actions, dict)
        or actions.keys() - {"devices", "zones", "keypads"}
        or actions.get("zones", []) != []
        or actions.get("keypads", []) != []
    ):
        return {}
    devices = actions.get("devices")
    if not isinstance(devices, list):
        return {}
    targets = {}
    for action in devices:
        if (
            not isinstance(action, dict)
            or action.keys() - {"device", "shadow", "relayShadow", "options"}
            or action.get("relayShadow", {}) != {}
            or action.get("options", {}) != {}
        ):
            return {}
        device = action.get("device")
        shadow = action.get("shadow")
        if not isinstance(device, str) or not device or device in targets:
            return {}
        if not isinstance(shadow, dict) or shadow.keys() - {"o", "v"}:
            return {}
        on, level = shadow.get("o"), shadow.get("v")
        if type(on) is not bool:
            return {}
        if "v" in shadow and (type(level) is not int or not 0 <= level <= 100):
            return {}
        targets[device] = (on, level)
    return targets


def discover(records: list[dict]) -> dict[str, Automation]:
    """Keep names, enabled flags and relevant actions. Drop schedules and unrelated data."""
    result = {}
    for record in records:
        identifier, name, enabled = record.get("id"), record.get("name"), record.get("enabled")
        if (
            isinstance(identifier, str)
            and identifier
            and isinstance(name, str)
            and name.strip()
            and isinstance(enabled, bool)
        ):
            result[identifier] = Automation(name.strip(), enabled, _targets(record.get("actions")))
    return result


def matching_preset(group: LightingGroup, presets: list[Automation]) -> str | None:
    """Describe observed state, never infer that a schedule actually ran."""
    states = {}
    for identifier, panel in group.panels.items():
        state = panel_state(panel)
        if panel.get("online") is not True or state is None:
            return None
        states[identifier] = state
    matches = []
    for preset in presets:
        if states.keys() != preset.targets.keys():
            continue
        if all(
            states[key][0] == on and (not on or level is None or states[key][1] == level)
            for key, (on, level) in preset.targets.items()
        ):
            matches.append(preset.name)
    if len(matches) > 1:
        return "Multiple matches"
    return matches[0] if matches else "Custom"
