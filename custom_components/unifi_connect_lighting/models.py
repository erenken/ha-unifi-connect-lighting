"""Conservative panel discovery and privacy-preserving diagnostic summaries."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

# Connect 3.24.33 reports the product in type.name, separate from the user's label.
PANEL_MODELS = frozenset({"ULED-AC", "ULED-AT"})
DIMMER_MODELS = frozenset({"UDIM-AC", "UDIM-AT"})
CANDIDATE_MODELS = PANEL_MODELS | DIMMER_MODELS
_SAFE_FIELDS = ("type", "model", "modelKey", "platform", "shadow", "featureFlags")
_SAFE_KEY = re.compile(r"^[a-zA-Z][a-zA-Z0-9_-]{0,47}$")
_PRIVATE_KEY = re.compile(
    r"password|secret|token|credential|cookie|session|auth|address|mac|email|serial|"
    r"location|latitude|longitude|username|deviceid|uuid|hostname|url|ssid",
    re.IGNORECASE,
)
_STATE_VALUE_KEYS = frozenset(
    {
        "brightness",
        "level",
        "power",
        "on",
        "ison",
        "light",
        "lighton",
        "islighton",
        "enabled",
        "online",
        "connected",
        "min",
        "max",
        "value",
    }
)


def model_of(device: dict[str, Any]) -> str | None:
    """Recognize explicit panel model strings, never infer from a device name."""
    device_type = device.get("type")
    candidates = [device.get("platform"), device.get("model"), device.get("modelKey")]
    if isinstance(device_type, dict):
        candidates = [
            device_type.get("name"),
            device_type.get("platform"),
            device_type.get("model"),
            device_type.get("modelKey"),
            *candidates,
        ]
    elif isinstance(device_type, str):
        candidates.append(device_type)
    for candidate in candidates:
        if isinstance(candidate, str):
            normalized = candidate.strip().upper()
            if normalized in CANDIDATE_MODELS:
                return normalized
    return None


def panels(devices: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Return only records with an explicitly recognized panel model."""
    return [device for device in devices if model_of(device) in PANEL_MODELS]


def dimmers(devices: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Return only explicitly recognized dimmer records."""
    return [device for device in devices if model_of(device) in DIMMER_MODELS]


def is_ac_panel(device: dict[str, Any]) -> bool:
    """Restrict active features to the captured hardware and a single URL segment."""
    product = device.get("type")
    identifier = device.get("id")
    return (
        isinstance(product, dict)
        and product.get("name") == "ULED-AC"
        and product.get("platform") == "ULP3AC"
        and isinstance(identifier, str)
        and re.fullmatch(r"[A-Za-z0-9_-]+", identifier) is not None
    )


def panel_actions(device: dict[str, Any]) -> dict[str, str]:
    """Resolve the console's per-action IDs without using display commands."""
    if not is_ac_panel(device):
        return {}
    actions = device["type"].get("supportedActions")
    if not isinstance(actions, list):
        return {}
    result = {}
    for action in actions:
        if not isinstance(action, dict) or action.get("name") not in ("on", "off", "dimming"):
            continue
        name, identifier = action["name"], action.get("id")
        if name in result or not isinstance(identifier, str) or not identifier:
            return {}
        result[name] = identifier
    return result if len(result) == 3 else {}


@dataclass
class LightingGroup:
    """A Connect group with directly assigned, controllable panels."""

    name: str
    panels: dict[str, dict[str, Any]] = field(default_factory=dict)


def lighting_groups(devices: list[dict[str, Any]]) -> dict[str, LightingGroup]:
    """Use stable membership IDs, never names or Home Assistant areas."""
    result: dict[str, LightingGroup] = {}
    for device in devices:
        memberships = device.get("groups")
        if not isinstance(memberships, list) or not panel_actions(device):
            continue
        for membership in memberships:
            if not isinstance(membership, dict):
                continue
            identifier, name = membership.get("id"), membership.get("name")
            if not isinstance(identifier, str) or not identifier.strip():
                continue
            if not isinstance(name, str) or not name.strip():
                continue
            group = result.setdefault(identifier, LightingGroup(name.strip()))
            group.panels[device["id"]] = device
    return result


def panel_state(device: dict[str, Any]) -> tuple[bool, int] | None:
    shadow = device.get("shadow")
    if not isinstance(shadow, dict):
        return None
    on, level = shadow.get("o"), shadow.get("v")
    if type(on) is not bool or type(level) is not int or not 0 <= level <= 100:
        return None
    return on, level


def _shape(value: Any, key: str = "", depth: int = 0) -> Any:
    """Return structure and limited numeric/boolean states, not raw strings."""
    if depth >= 8:
        return "<depth limit>"
    if isinstance(value, dict):
        result = {}
        for child_key, child_value in list(value.items())[:100]:
            if (
                isinstance(child_key, str)
                and _SAFE_KEY.fullmatch(child_key)
                and not _PRIVATE_KEY.search(child_key)
            ):
                result[child_key] = _shape(child_value, child_key, depth + 1)
        return result
    if isinstance(value, list):
        return [_shape(item, key, depth + 1) for item in value[:10]]
    if key.lower() in _STATE_VALUE_KEYS and type(value) in (bool, int, float):
        return value
    if value is None:
        return None
    return f"<{type(value).__name__}>"


def diagnostic_summary(devices: list[dict[str, Any]]) -> dict[str, Any]:
    """Summarize likely panel schemas without names, IDs, addresses or tokens."""
    matched = [device for device in devices if model_of(device) is not None]
    return {
        "total_devices": len(devices),
        "candidate_panels": len(panels(devices)),
        "candidate_dimmers": len(dimmers(devices)),
        "automations_discovered": None,
        "candidate_models": sorted(CANDIDATE_MODELS),
        "device_shapes": [
            {
                "recognized_model": model_of(device),
                "fields": {key: _shape(device[key], key) for key in _SAFE_FIELDS if key in device},
            }
            for device in (matched or devices)[:20]
        ],
    }
