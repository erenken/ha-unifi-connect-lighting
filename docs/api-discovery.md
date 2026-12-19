# Connect API discovery

## Observed in Connect 3.24.33

The local HTTPS web UI returned HTTP 200 for these GET requests. Each response
wrapped its records in a `data` array.

- `/proxy/connect/api/v2/devices?shadow=true` returns adopted device records,
  product type, shadow and feature flags.
- `/proxy/connect/api/v2/devices/types` lists products and supported actions.
- `/proxy/connect/api/v2/groups` lists the group hierarchy, children and
  supported actions.
- `/proxy/connect/api/v2/automation` returns automation records including
  `enabled`, `events.schedules` and `actions.devices`. The integration reads
  names, enabled flags and panel actions.

Offline replay of two Connect 3.24.33 captures found three automations targeting
exactly the two panels in one group. Discovery accepts the observed panel power
and brightness fields and excludes mixed actions from preset matching. The
matching preset sensor was observed in Home Assistant after the HACS upgrade.

### Recovery after a Connect restart

In a live test, both ULED-AC panels became available again after the Connect
application restarted. Home Assistant stayed running throughout the test.
The integration recovered without a reload or a sign-in prompt.

After recovery, on/off and brightness controls worked, power readings resumed,
and the preset dropdown and Run buttons worked. Home Assistant reflected wall
dimmer changes immediately. Apple Home could still control the group.

### WebSocket synchronization

The local UI opened `/proxy/connect/` on the authenticated console. It sent a
compressed `set_info` request with platform `web` at connection and every 60
seconds. Each binary part starts with four one-byte fields (part, encoding,
compression and reserved) followed by a big-endian 32-bit payload length.
Incoming panel messages had two uncompressed JSON parts, an event header and a
device record.

The physical dimmer capture contained seven pairs of `DEVICE_UPDATED` messages.
Each pair reported matching power and brightness for the two panels. The
accompanying `UID_ITEM_STATUS_UPDATED` events also referenced individual
devices. No separate UDIM-AC press event was observed. The integration applies
only validated panel state to known ULED-AC devices. It cannot infer who
operated a light from these updates.

| Product in `type.name` | `type.platform` | Observations |
| --- | --- | --- |
| ULED-AC | `ULP3AC` | Boolean `shadow.o` and integer `shadow.v` |
| UDIM-AC | `ULD3AC` | Top-level `online` boolean for connectivity |

The panel reports brightness limits of 0–100 in `featureFlags.brightness`.
Neither `shadow.bledEnabled` nor `shadow.locating` on the dimmer establishes
button or load state.

The AT models appeared in the catalog only. No AT commands have been verified.

The [synthetic inventory fixture](../tests/fixtures/connect_inventory.json)
preserves the fields used for recognition. Never match the user-editable
top-level device name.

## Individual ULED-AC control

All six observed requests used
`PATCH /proxy/connect/api/v2/devices/{device-id}/status`. The path uses the
inventory device ID. The JSON body uses the matching **action ID** from that
panel's `type.supportedActions`. The browser included a CSRF header. Synthetic
examples follow.

```json
{"id":"act-off","name":"off","args":{}}
```

```json
{"id":"act-on","name":"on","args":{}}
```

```json
{"id":"act-dim","name":"dimming","args":{"value":73}}
```

HTTP 200 with `err: null` and `data: "OK"` acknowledged each request. Matching
device updates confirmed `shadow.o` as the on/off flag and `shadow.v` as
brightness in percent. Dimming to 73 and 46 changed the reported level. Off and
on preserved the previous level. The UI did not demonstrate dimming to zero. The
integration maps zero to off and positive Home Assistant levels to 1–100%. From
off, a brightness request sends on followed by dimming. The capture did
not isolate this sequence.

## Power and other requests

- `GET /proxy/connect/api/v2/devices/{device-id}/powerStats` with
  `interval=15m&current=true` returned one sample with `dataTime`, `instantMA`
  and `instantMW`. Divide `instantMW` by 1,000 for watts. Missing data means
  unavailable. The browser also requested history with `current=false`.
- `PATCH /proxy/connect/api/v2/devices/status?group={group-id}` used a separate
  group dimming payload including `category`. The group ID matched the panels'
  `groups[].id` in the device inventory. That inventory also provides
  `groups[].name`, so discovery needs no separate request. Group lights send
  individual panel commands because native group on/off requests have
  not been verified.
- `POST /proxy/connect/api/v2/automation/{automation-id}` had no body and
  returned HTTP 200 with `data.requestId`. For each of three enabled presets,
  both panel WebSocket updates matched the requested settings within about 100
  ms. The response acknowledges the request. Use panel state to verify the
  outcome. The Run buttons and matching preset sensor were verified in Home
  Assistant.

## Read-only inventory request

```http
POST /api/auth/login
GET /proxy/connect/api/v2/devices?shadow=true
```

The login response can provide a session cookie and CSRF header; neither is
written to disk. The client accepts a plain array or a `data` array. A different
response format fails explicitly.

To test from your local checkout without Home Assistant:

```powershell
.\.venv\Scripts\python.exe scripts/discover.py console.example
```

Local HTTPS login was verified separately from the capture. Bare
hosts use verified HTTPS. For a self-signed or otherwise invalid certificate,
`--insecure` keeps HTTPS but disables certificate verification, allowing
impersonation. Explicit HTTP sends credentials and session data in cleartext.
Use either exception only on a trusted network. The client rejects redirects and
never falls back to HTTP.

```powershell
.\.venv\Scripts\python.exe scripts/discover.py https://console.example --insecure
.\.venv\Scripts\python.exe scripts/discover.py http://console.example:8080
```

Replace the example host and port with the console's actual address. Only use
HTTP if the console accepts login and session cookies over HTTP. The script
prompts for credentials and prints a restricted diagnostic summary. Review it
before sharing.

## Capture the actual lighting protocol

1. Sign in normally to the local UniFi OS UI, open **Connect**.
2. Open Edge or Chrome DevTools (F12) → **Network**. Select **All**, clear the
   list and reload Connect after sign-in so the WebSocket handshake is included.
   Do not capture login.
3. Select a single safe test panel. Observe the device inventory request and the
   panel record in the response.
4. Turn the test panel off, on, then adjust brightness to a known midrange
   value. Restore the original state.
5. For a dedicated dimmer capture, leave the browser controls alone. Use the
   wall dimmer to turn the lights off and on, then dim down and brighten. Pause
   a few seconds between actions, note the sequence and restore the original
   state. Include WebSocket traffic so we can distinguish a physical press from
   a panel update.
6. For Connect automations, find the list request and inspect the response for a
   safe lighting-only automation. If safe to execute, capture Run once; capture
   enable/disable only if it won't interfere with an active schedule, and
   restore the original state.
7. Record the HTTP method, relative path (replace device/automation/site
   identifiers), JSON payload, HTTP status and relevant sanitized response
   fields. For WebSocket events, keep only the relevant sanitized message
   structure.

Keep HAR files outside the checkout. Even a browser's sanitized export can
contain CSRF headers, private device records and response bodies. For local
analysis, save a short capture and provide its local path. Never upload a raw
HAR or paste "Copy as cURL". When sharing excerpts, omit headers, cookies, CSRF
tokens, real IP/MAC addresses, serials, account details and private names.
Replace identifiers consistently with `panel-1`, `dimmer-1` and `automation-1`.

| Operation | Evidence needed |
| --- | --- |
| Device discovery | UDIM-AC device and accurate connection state |
| Brightness | Low levels, turning on at a specific level and zero/off |
| Dimmer | Readback or event payload for press/level controls |
| Automation inventory | Device targets and group behavior for a safe test |
| Run or toggle automation | Exact request and result for a safe test |

This is the information needed to implement actual control safely; do not guess
IDs or borrow display-only action payloads.
