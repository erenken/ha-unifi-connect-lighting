# Design

## Architecture

- **API client** uses verified HTTPS by default, with explicit HTTP or an HTTPS
  verification opt-out. It isolates cookies per console, rejects redirects,
  applies timeouts, handles CSRF headers and retries authentication once after
  HTTP 401.
- **Coordinator** applies local WebSocket power and brightness updates to panel
  and group entities. Inventory polling continues every 30 seconds for
  membership, availability, session renewal and missed messages. If the stream
  drops, reconnection backs off from 2 to 60 seconds.
- **Model layer:** recognizes exact lighting/dimmer product names, excludes
  display devices, generates limited diagnostic summaries.
- **Home Assistant platforms** include diagnostic counts, UDIM-AC connectivity,
  group lights and ULED-AC lights and power sensors. Group and individual light
  commands share a per-console lock and refresh inventory after the sequence.
  Each enabled power sensor polls independently.

## Entity types

Automation inventory refreshes independently of panel updates. The matching
preset sensor uses exact target IDs and compares individual panel states instead
of group averages. It ignores non-lighting actions and mixed targets. Run
buttons, the group selector and light effects share a command lock and recheck
group membership and the enabled preset before sending one request. Effects
and the selector verify that the chosen label still maps to the same
automation. Only panel observations change the displayed selection. The
integration leaves schedules unchanged.

| Capability | Home Assistant | HomeKit Bridge |
| --- | --- | --- |
| Panel power and brightness | `LightEntity` (brightness) | Lightbulb |
| Connect group | `LightEntity` (brightness and effects) | Dimmable light |
| Dimmer connectivity | `BinarySensorEntity` | Exclude |
| Run a Connect automation | `ButtonEntity` | Momentary switch |
| Lighting preset | `SelectEntity` | Exclude for one group tile |

The integration does not expose schedule switches or independent dimmer
loads. Dimmer connectivity alone cannot identify individual button presses.

### Apple Home preset controls

The [bridge accessory mapping](https://github.com/home-assistant/core/blob/dev/homeassistant/components/homekit/accessories.py)
creates separate accessories for lights and selectors. Its
[light service](https://github.com/home-assistant/core/blob/dev/homeassistant/components/homekit/type_lights.py)
does not map effects. The selector creates one outlet service per option.
[Apple supports multiple services per accessory](https://developer.apple.com/documentation/homekit/hmservice),
but the Home app controls their presentation. A custom bridge could test a
light with additional switches. It would need its own pairing and a live iOS
test to establish how the controls appear. The existing bridge remains the
only HomeKit path in this integration.

## Control acceptance criteria

1. Verify discovery, stable per-console device/automation IDs and explicit
   support for each capability.
2. Capture method, path, body, success/error response and observed state
   transition on a disposable test device or safe test automation.
3. Define brightness scale and zero/off behavior from observed hardware; convert
   to HA's 1–255 on range with explicit off semantics.
4. Serialize overlapping commands, never treat failed writes as success, poll
   afterward, avoid optimistic state when actual state is unknown.
5. For dimmers, verify event identity, type, duplicate suppression and reconnect
   behavior.
6. For automation actions, distinguish triggering from enabling/disabling and
   avoid automatic replays.
7. Add fixture-verified transport tests, HA entity/availability tests, hardware
   checks, and HomeKit Bridge checks before advertising support.
