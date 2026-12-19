"""Binary messages observed on the local Connect 3.24.33 WebSocket."""

from __future__ import annotations

import json
import struct
import time
import uuid
import zlib

from .models import is_ac_panel, panel_state

_HEADER = struct.Struct(">BBBBI")
MAX_MESSAGE = 1024 * 1024


def client_info() -> bytes:
    """Build a fresh set_info request using the observed two-part wire format."""
    metadata = {
        "id": str(uuid.uuid4()),
        "type": "request",
        "action": "set_info",
        "timestamp": time.time_ns() // 1_000_000,
    }
    message = bytearray()
    for kind, content in enumerate((metadata, {"platform": "web"}), start=1):
        encoded = zlib.compress(json.dumps(content, separators=(",", ":")).encode())
        message.extend(_HEADER.pack(kind, kind, 1, 0, len(encoded)))
        message.extend(encoded)
    return bytes(message)


def panel_update(message: bytes) -> tuple[str, bool, int] | None:
    """Read only the observed uncompressed DEVICE_UPDATED frames. Ignore other traffic."""
    if len(message) > MAX_MESSAGE:
        return None
    offset = 0
    for kind in (1, 2):
        if len(message) - offset < _HEADER.size:
            return None
        part, encoding, compressed, reserved, size = _HEADER.unpack_from(message, offset)
        if (part, encoding, compressed, reserved) != (kind, 1, 0, 0):
            return None
        offset += _HEADER.size
        if size > len(message) - offset:
            return None
        try:
            data = json.loads(message[offset : offset + size])
        except (ValueError, RecursionError):
            return None
        offset += size
        if not isinstance(data, dict):
            return None
        if kind == 1 and (data.get("type") != "event" or data.get("name") != "DEVICE_UPDATED"):
            return None
    if offset != len(message) or not is_ac_panel(data):
        return None
    state = panel_state(data)
    return (data["id"], *state) if state else None
