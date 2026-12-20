# UniFi Connect Lighting

[![Build and Test](https://github.com/erenken/ha-unifi-connect-lighting/actions/workflows/build-tests.yml/badge.svg)](https://github.com/erenken/ha-unifi-connect-lighting/actions/workflows/build-tests.yml)
[![HACS Custom](https://img.shields.io/badge/HACS-Custom-orange.svg)](https://github.com/hacs/integration)
[![Version](https://img.shields.io/github/v/release/erenken/ha-unifi-connect-lighting?label=version&sort=semver)](https://github.com/erenken/ha-unifi-connect-lighting/releases)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

Control [UniFi Connect](https://ui.com/) LED panels and lighting groups locally
from [Home Assistant](https://www.home-assistant.io/). Adjust brightness, run
Connect presets and monitor panel power use. With
[HomeKit Bridge](https://www.home-assistant.io/integrations/homekit/), you can
control a whole group from one dimmable light in Apple Home.

## Requirements

- Home Assistant 2026.8 or later.
- A locally reachable UniFi OS console running Connect with an adopted light or
  dimmer.
- A dedicated local UniFi account with Connect read access. Grant control
  permissions to operate lights and run presets. Cloud-only accounts and MFA
  flows are unsupported.
- Verified HTTPS is recommended. See [configuration](#configuration) for other
  connection modes.

## Devices and entities

| Device or feature | Home Assistant | HomeKit Bridge |
| --- | --- | --- |
| Connect group | Dimmable light with preset effects | One tile per group |
| ULED-AC panel | Dimmable light | Optional separate tile |
| ULED-AC power | Watts, where supported | Exclude |
| UDIM-AC dimmer | Connectivity sensor | Exclude |
| Connect automation | Sensor, buttons and dropdown | Optional separate tile |
| Diagnostics | Panel, dimmer and automation counts | Exclude |

Home Assistant discovers groups automatically. Matching presets, Run buttons and
the dropdown have been verified in Home Assistant. Physical dimmer button events
are unavailable.

Verified with UniFi Connect 3.24.33. The PoE models ULED-AT and UDIM-AT remain
untested. See
[observed API responses](docs/api-discovery.md#observed-in-connect-32433).

## Installation

### HACS (custom repository)

1. Open **HACS** in Home Assistant, open the menu and choose **Custom
   repositories**.
2. Add `https://github.com/erenken/ha-unifi-connect-lighting` as category
   **Integration**.
3. Install **UniFi Connect Lighting**.
4. Restart Home Assistant.

### Manual

Download the integration ZIP from
[GitHub Releases](https://github.com/erenken/ha-unifi-connect-lighting/releases)
and extract it into your Home Assistant configuration directory. Check that
`custom_components/unifi_connect_lighting/manifest.json` is present, then
restart Home Assistant.

For manual updates, replace the integration folder with the copy from the new
ZIP. Keep your configuration entry and entity settings.

### Configuration

Under **Settings → Devices & services → Add integration**, search for **UniFi
Connect Lighting**. Enter your local credentials and the console address without
a path. The integration validates the device list during setup and polls every
30 seconds.

| Connection | Example host | Verify certificate |
| --- | --- | --- |
| HTTPS (default) | `console.example` | Enabled |
| HTTPS with a self-signed certificate | `https://console.example` | Disabled |
| HTTP | `http://console.example:8080` | Does not apply |

You can include an HTTPS port, for example `https://console.example:8443`. For
HTTP, include the `http://` prefix.

HTTP exposes credentials and session data in cleartext. Disabling certificate
verification allows a server to impersonate the console. Use these exceptions
only on a trusted network. The integration never follows redirects or switches
to HTTP automatically.

If the console redirects HTTP to HTTPS, enter its bare IP address or an explicit
`https://` address. Unchecking certificate verification does not enable HTTPS
for an `http://` address. A redirect can fail during login before the
integration requests the device list.

Home Assistant creates diagnostic sensors for panel, dimmer and automation
counts. If the counts are unexpected, compare the integration's diagnostics with
the Connect UI. See [API discovery](docs/api-discovery.md).

### Connect lighting groups

Each Connect group with at least one directly assigned ULED-AC panel advertising
on, off and dimming gets a light named after the group. No Home Assistant helper
is needed. The integration checks membership on each inventory refresh, normally
every 30 seconds. It ignores dimmers, displays and unsupported models.

Group lights work independently of the individual light entities. Disabling an
individual entity does not remove the panel from the group. To prevent group
control, disable the group light or change membership in Connect.

The group is on when any available member is on. Brightness averages the lit
panels. Commands run sequentially on available panels, so lights may change
slightly apart. If a command fails, the sequence stops and the integration reads
back the current state. Groups with no available members become unavailable.

### Automation discovery and presets

The **UniFi Connect lighting automations discovered** sensor lists automation
names and enabled flags in its attributes. These names are visible in Home
Assistant. Downloadable diagnostics include only the automation count. The list
refreshes every five minutes. If Connect denies access, the lights remain
available.

The **Matching preset** sensor appears on groups with a panel-only automation
targeting exactly the supported panels in the group. Its attributes list the
matching group's presets. It compares each panel's power state and requested
brightness, including settings from disabled schedules. A match describes the
lights now and cannot tell you which schedule ran.

Expect **Custom** for other settings, **Multiple matches** for ambiguous
settings and **Unknown** when a panel is offline. The sensor becomes unavailable
if the group no longer has eligible presets or the automation request fails.

Open the group light in Home Assistant and choose an **Effect** to run an
enabled Connect preset. Individual panels keep their usual brightness controls.
For an automation, use the group entity and the exact effect name from your
installation. For example, a group with a preset named Reading can use

```yaml
action: light.turn_on
target:
  entity_id: light.test_room
data:
  effect: Reading
```

The preset sets each panel's power and brightness. Omit brightness when
choosing an effect. A preset that turns all panels off also works here.
Home Assistant clears the active effect when the group is off, a panel is
offline or the reported settings do not match exactly one enabled preset.

You can still use **Lighting preset** on the group device, press a **Run**
button or use **Button: Press** in a Home Assistant automation.

The selection follows the reported panel settings, including changes from the
wall dimmer. **Custom** and **Multiple matches** describe the current state and
never run a preset. Use the individual Run button to reapply the current preset.

The dropdown considers only enabled presets. The **Matching preset** sensor also
checks disabled schedules, so the two can differ. Duplicate preset names get
numbered labels. The dropdown becomes unavailable if a member goes offline or no
eligible presets remain.

Buttons appear for enabled panel-only presets with exactly the group's supported
panels. All members must be online. A press checks the latest group and preset,
then sends one Run request to Connect. Watch **Matching preset** for the
resulting light settings. The integration never changes schedules. Keep just the
group light in HomeKit Bridge for one tile.

### UDIM-AC wall dimmer

Each matching dimmer appears as a separate device with a connectivity sensor
enabled by default. Connected and disconnected describe the dimmer's connection
to Connect. If inventory is missing or unreadable, the sensor becomes
unavailable. This sensor cannot tell you whether the lights are on or a button
was pressed.

### Check panel controls and power readings

Panel lights and supported power sensors are enabled by default. Entities you
disabled manually stay disabled. Home Assistant's preference to disable new
entities is respected.

1. Under **Settings → Devices & services → Entities**, filter by UniFi Connect
   Lighting and select a safe test panel.
2. Compare its **Power** reading with Connect. This sensor appears only when the
   panel advertises power monitoring.
3. Record the original state, test off, on and brightness, then restore it.
   Check the physical panel and Connect after each change.
4. Use the physical dimmer and watch both the panel and group in Home Assistant.
   The integration listens for local WebSocket updates and refreshes inventory
   after commands. It also polls every 30 seconds if a message is missed. New
   individual panels are registered on integration reload.

### Connection recovery

After a UniFi Connect restart, the integration reconnects automatically.
In a live test, both panels, power readings, presets and wall dimmer updates
recovered without restarting Home Assistant or reloading the integration.

### Apple Home / HomeKit Bridge

Live testing in Apple Home confirmed that one group light can turn both ULED-AC
panels on and off and adjust their brightness through Home Assistant’s HomeKit
Bridge.

For one Apple Home tile, first test the Connect group light in Home Assistant.
Under **Settings → Devices & services → HomeKit Bridge → Configure**, include
the group light and exclude its individual panels, any duplicate group helper
and the diagnostic sensors. Leave **Lighting preset** out for a single tile.

HomeKit Bridge sends power and brightness for the group light. Apple Home
does not show Home Assistant effects below the brightness slider. For preset
controls on a separate tile, include the **Select** domain and explicitly
select the group's **Lighting preset** entity. The bridge represents each
option as a switch. A **Custom** switch can appear when panel settings differ
from the presets. It does not run an automation.

If the group responds only at polling intervals, compare the integration
diagnostics field `websocket_panel_updates` before and after moving the wall
dimmer. It counts recognized panel messages since setup or reload. One dimmer
change can update several panels. The count does not identify the source of a
change.

## Repository Structure

```text
ha-unifi-connect-lighting/
├── custom_components/unifi_connect_lighting/  # HA integration
├── docs/                                # API capture and developer guidance
├── scripts/                             # API discovery and package builder
├── tests/
│   ├── unit/                            # Offline transport and schema tests
│   └── ha/                              # HA config flow and lifecycle tests
├── .vscode/                             # Shared IDE configuration and tasks
├── .github/workflows/                    # Build, PR checks and releases
├── hacs.json                             # HACS metadata
└── pyproject.toml                        # Ruff and pytest settings
```

## Build and Test

**Windows with Python 3.15** — Follow the
[PowerShell and VS Code setup](CONTRIBUTING.md#windows-and-powershell) to run
unit tests, lint and build the ZIP with your installed Python. You can leave the
Home Assistant runtime tests to GitHub Actions.

With a virtual environment active, run these commands from the repository root
using Python 3.12 or later.

```sh
python -m pip install -r requirements-dev.txt
python -m ruff check .
python -m ruff format --check .
python -m unittest discover -s tests/unit -v
python scripts/build.py
```

### Home Assistant integration tests

To reproduce the GitHub Actions environment locally, use a separate Linux or WSL
environment with Python 3.14 (at least 3.14.2). Activate that environment before
installing the Home Assistant test dependencies.

```sh
python -m pip install -r requirements-ha-test.txt
python -m pytest tests/ha -q
```

The [Build and Test workflow](.github/workflows/build-tests.yml) packages an
untested ZIP for each `work/*` push. PRs targeting `main` require unit tests on
Python 3.12, 3.13 and 3.14, lint and formatting checks, Home Assistant tests and
ZIP packaging. See [contributing](CONTRIBUTING.md) for branch protection and VS
Code setup.

HACS installs the versioned component from the release tag. The attached ZIP is
for manual extraction into the Home Assistant configuration directory. See the
[release guide](docs/releases.md).

## Documentation & Usage

- [Developer and VS Code setup](CONTRIBUTING.md)
- [Connect API discovery and hardware validation](docs/api-discovery.md)
- [Design and HomeKit entity mapping](docs/design.md)
- [Changelog](CHANGELOG.md)

## License

[MIT](LICENSE). The project is independently maintained and is not affiliated
with Ubiquiti or Home Assistant. The local authentication and discovery approach
was informed by
[iamslan/ha-unifi-connect](https://github.com/iamslan/ha-unifi-connect),
licensed under MIT.

## Contributor checks

See [AGENT.md](AGENT.md) for the branch policy, validation commands and release guidance.
