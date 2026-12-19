# Connect API discovery

First hardware target: UniFi Connect **3.24.33** on a UDM console. The read endpoint below is based on the independent MIT-licensed Connect display integration, **not** a verified ULED contract.

## Read-only inventory request

```http
POST /api/auth/login
GET /proxy/connect/api/v2/devices?shadow=true
```

The login response can provide a session cookie and CSRF header; neither is written to disk. The client accepts a plain array or a `data` array. A different response format fails explicitly.

To test from your local checkout without Home Assistant:

```powershell
.\.venv\Scripts\python.exe scripts/discover.py <console-host>
```

Only for a trusted local self-signed console, you may use `--insecure`. This opts out of TLS verification, so credentials could be intercepted if the network is compromised. Credentials are entered interactively; the script has no device-write code. It prints a restricted diagnostic summary. Review it before sharing.

## Capture the actual lighting protocol

1. Sign in normally to the local UniFi OS UI, open **Connect**.
2. Open Edge or Chrome DevTools (F12) → **Network**; select **Fetch/XHR** and clear the current requests. Do not capture login.
3. Select a single safe test panel. Observe the device inventory request and the panel record in the response.
4. Turn the test panel off, on, then adjust brightness to a known midrange value. Restore the original state.
5. For a physical dimmer, observe its model record, then press on/off and change its level. Check whether Connect receives separate WebSocket messages or only reports state.
6. For Connect automations, find the list request and inspect the response for a safe lighting-only automation. If safe to execute, capture Run once; capture enable/disable only if it won't interfere with an active schedule, and restore the original state.
7. Record the HTTP method, relative path (replace device/automation/site identifiers), JSON payload, HTTP status and relevant sanitized response fields. For WebSocket events, keep only the relevant sanitized message structure.

Never use "Copy as cURL" or upload a raw HAR. Those can contain login/session credentials. Omit headers, cookies, CSRF tokens, real IP/MAC addresses, serials, account details and private names. Replace identifiers consistently with `panel-1`, `dimmer-1` and `automation-1`.

| Operation | Evidence needed |
|---|---|
| Device discovery | One sanitized ULED-AC record and a dimmer record |
| Light power on/off | Exact request method/path/body and result |
| Brightness | Request method/path/body, level range and subsequent reported state |
| Dimmer | Readback or event payload for press/level controls |
| Automation inventory | Method/path and one sanitized automation record |
| Run or enable/disable automation | Exact request and result; only safe test automations |

This is the information needed to implement actual control safely; do not guess IDs or borrow display-only action payloads.
