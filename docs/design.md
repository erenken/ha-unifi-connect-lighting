# Design

## Architecture

- **API client** uses verified HTTPS by default, with explicit HTTP or an HTTPS verification opt-out. It isolates cookies per console, rejects redirects, applies timeouts, handles CSRF headers and retries authentication once after HTTP 401.
- **Coordinator** applies local WebSocket power and brightness updates to panel and group entities. Inventory polling continues every 30 seconds for membership, availability, session renewal and missed messages. If the stream drops, reconnection backs off from 2 to 60 seconds.
- **Model layer:** recognizes exact lighting/dimmer product names, excludes display devices, generates limited diagnostic summaries.
- **Home Assistant platforms** include diagnostic counts, UDIM-AC connectivity, group lights and ULED-AC lights and power sensors. Group and individual light commands share a per-console lock and refresh inventory after the sequence. Each enabled power sensor polls independently.

## Intended entity types

Automation inventory refreshes independently of panel updates. The matching preset sensor uses exact target IDs and compares individual panel states instead of group averages. It ignores non-lighting actions and mixed targets. Run buttons and the group selector share a command lock and recheck group membership and the enabled preset before sending one request. The selector also checks that the chosen label still maps to the same automation. Only panel observations change the displayed selection. Schedule changes remain future work.

| Capability | Home Assistant | HomeKit Bridge |
|---|---|---|
| Individual panel power and brightness | `LightEntity`, brightness color mode | Lightbulb |
| Physical dimmer action | Device triggers (and event entity for HA) | Programmable switch via device triggers |
| Physical dimmer's linked load, if independently controllable | `LightEntity` | Lightbulb |
| Run an existing Connect automation once | `ButtonEntity` | Momentary switch |
| Enable/disable a Connect automation, if the API provides a persistent state | `SwitchEntity` | Switch |

Use the documented HA bridge mapping instead of inventing HomeKit accessories. Device triggers require an observed event source; polling a dimmer status alone cannot reliably represent individual presses.

## Control acceptance criteria

1. Verify discovery, stable per-console device/automation IDs and explicit support for each capability.
2. Capture method, path, body, success/error response and observed state transition on a disposable test device or safe test automation.
3. Define brightness scale and zero/off behavior from observed hardware; convert to HA's 1–255 on range with explicit off semantics.
4. Serialize overlapping commands, never treat failed writes as success, poll afterward, avoid optimistic state when actual state is unknown.
5. For dimmers, verify event identity, type, duplicate suppression and reconnect behavior.
6. For automation actions, distinguish triggering from enabling/disabling and avoid automatic replays.
7. Add fixture-verified transport tests, HA entity/availability tests, hardware checks, and HomeKit Bridge checks before advertising support.
