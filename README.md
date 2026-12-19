[![Build and Test](https://github.com/erenken/ha-unifi-connect-lighting/actions/workflows/build-tests.yml/badge.svg)](https://github.com/erenken/ha-unifi-connect-lighting/actions/workflows/build-tests.yml) [![HACS Custom](https://img.shields.io/badge/HACS-Custom-orange.svg)](https://github.com/hacs/integration) [![Version](https://img.shields.io/github/v/release/erenken/ha-unifi-connect-lighting?include_prereleases&label=version)](https://github.com/erenken/ha-unifi-connect-lighting/releases) [![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

# UniFi Connect Lighting

A local [Home Assistant](https://www.home-assistant.io/) custom integration for [UniFi Connect](https://ui.com/) LED lighting, dimmer switches and automations. Designed to expose native Home Assistant entities that can also be selected in [HomeKit Bridge](https://www.home-assistant.io/integrations/homekit/).

> **Development status — preview.** Live testing with Connect 3.24.33 confirmed local HTTPS login, ULED-AC discovery, switching and power readings. Group lights, individual ULED-AC lights and supported power sensors are enabled by default. See the [changelog](CHANGELOG.md) for versions.

## Requirements

- Home Assistant 2026.8 or later (development target; CI tests 2026.12.2).
- A locally reachable UniFi OS console running Connect; an adopted light or dimmer.
- A dedicated local UniFi account with Connect read access. Grant panel control permissions only if testing lights. Cloud-only accounts and MFA flows are unsupported.
- Verified HTTPS is recommended. See [configuration](#configuration) for other connection modes.

## Devices & entity roadmap

| Device or feature | Model / entity | Status | HomeKit goal |
|---|---|---|---|
| Connect lighting group | `light` | Automatic discovery, on/off and brightness for direct ULED-AC members | One dimmable tile per group |
| AC LED panel | ULED-AC / `light` | On/off and brightness | Dimmable light |
| AC panel power | ULED-AC / `sensor` | Watts on panels reporting power support | Exclude from bridge |
| PoE LED panel | ULED-AT / `light` | Candidate discovery; untested | Dimmable light |
| AC dimmer | UDIM-AC / connectivity `binary_sensor` | Read-only connectivity, button events pending | Programmable switch if events are available |
| PoE dimmer | UDIM-AT / device triggers | Candidate discovery; untested | Programmable switch |
| Connect automation | Inventory, matching preset, Run buttons and lighting preset dropdown | Matching and buttons verified live. Dropdown pending live validation | Exclude from bridge |
| Discovery diagnostics | `sensor` | Panel, dimmer and automation counts | Exclude from bridge |

Offline replay of a Connect 3.24.33 inventory capture recognized ULED-AC and UDIM-AC records by product name and excluded displays. See [observed API responses](docs/api-discovery.md#observed-in-connect-32433).

## Installation

For development/testing only. No stable release has been published.

### HACS (custom repository)

Installation through HACS was verified with `v0.1.0-alpha.1`.

1. Open **HACS** in Home Assistant, open the menu and choose **Custom repositories**.
2. Add `https://github.com/erenken/ha-unifi-connect-lighting` as category **Integration**.
3. Install **UniFi Connect Lighting** and select the desired release. Enable prereleases to see alpha, beta or release candidate builds.
4. Restart Home Assistant.

### Manual

Copy `custom_components/unifi_connect_lighting/` to your Home Assistant configuration's `custom_components/` directory, or extract the CI preview ZIP into the configuration directory. Restart Home Assistant.

### Configuration

Under **Settings → Devices & services → Add integration**, search for **UniFi Connect Lighting**. Enter your local credentials and the console address without a path. The integration validates the device list during setup and polls every 30 seconds.

| Connection | Example host | Setting |
|---|---|---|
| Verified HTTPS (default) | `console.example` or `https://console.example:8443` | Leave certificate verification enabled |
| HTTPS with a self-signed or invalid certificate | `https://console.example` | Uncheck **Verify certificate (HTTPS only)** |
| HTTP | `http://console.example:8080` | Use an explicit `http://` address. Certificate verification does not apply |

HTTP exposes credentials and session data in cleartext. Disabling certificate verification allows a server to impersonate the console. Use these exceptions only on a trusted network. The integration never follows redirects or switches to HTTP automatically.

If the console redirects HTTP to HTTPS, enter its bare IP address or an explicit `https://` address. Unchecking certificate verification does not enable HTTPS for an `http://` address. A redirect can fail during login before the integration requests the device list.

Home Assistant creates diagnostic sensors for panel, dimmer and automation counts. If the counts are unexpected, compare the integration's diagnostics with the Connect UI. See [API discovery](docs/api-discovery.md).

### Connect lighting groups

Each Connect group with at least one directly assigned ULED-AC panel advertising on, off and dimming gets a light named after the group. No Home Assistant helper is needed. The integration checks membership on each inventory refresh, normally every 30 seconds. It ignores dimmers, displays and unsupported models.

Group lights work independently of the individual light entities. Disabling an individual entity does not remove the panel from the group. To prevent group control, disable the group light or change membership in Connect.

The group is on when any available member is on. Brightness averages the lit panels. Commands run sequentially on available panels, so lights may change slightly apart. If a command fails, the sequence stops and the integration reads back the current state. Groups with no available members become unavailable.

### Automation discovery and presets

The **UniFi Connect lighting automations discovered** sensor lists automation names and enabled flags in its attributes. These names are visible in Home Assistant. Downloadable diagnostics include only the automation count. The list refreshes every five minutes. If Connect denies access, the lights remain available.

The **Matching preset** sensor appears on groups with a panel-only automation targeting exactly the supported panels in the group. Its attributes list the matching group's presets. It compares each panel's power state and requested brightness, including settings from disabled schedules. A match describes the lights now and cannot tell you which schedule ran.

Expect **Custom** for other settings, **Multiple matches** for ambiguous settings and **Unknown** when a panel is offline. The sensor becomes unavailable if the group no longer has eligible presets or the automation request fails.

Starting with `v0.2.0-alpha.2`, open the group device and press **Run** beside the desired preset. You can also use **Button: Press** in a Home Assistant automation. Version `v0.2.0-alpha.1` has only the sensors.

Starting with `v0.2.0-alpha.3`, the same device has a **Lighting preset** dropdown. Select a preset to run it once. The selection follows the reported panel settings, including changes from the wall dimmer. **Custom** and **Multiple matches** describe the current state and never run a preset. Use the individual Run button to reapply the current preset.

The dropdown considers only enabled presets. The **Matching preset** sensor also checks disabled schedules, so the two can differ. Duplicate preset names get numbered labels. The dropdown becomes unavailable if a member goes offline or no eligible presets remain.

Buttons appear for enabled panel-only presets with exactly the group's supported panels. All members must be online. A press checks the latest group and preset, then sends one Run request to Connect. Watch **Matching preset** for the resulting light settings. The integration never changes schedules. Keep just the group light in HomeKit Bridge for one tile.

### UDIM-AC wall dimmer

Each matching dimmer appears as a separate device with a connectivity sensor enabled by default. Connected and disconnected describe the dimmer's connection to Connect. If inventory is missing or unreadable, the sensor becomes unavailable. This sensor cannot tell you whether the lights are on or a button was pressed.

To update a manual installation, copy the full `unifi_connect_lighting` folder from the latest build over the existing folder in `custom_components`, then restart Home Assistant. Keep the existing configuration entry and entity settings.

### Test one ULED-AC panel

Upgrading from an earlier alpha enables panel lights and power sensors disabled by the integration. Entities you disabled manually stay disabled. Home Assistant's preference to disable new entities is respected.

1. Under **Settings → Devices & services → Entities**, filter by UniFi Connect Lighting and select a safe test panel.
2. Compare its **Power** reading with Connect. This sensor appears only when the panel advertises power monitoring.
3. Record the original state, test off, on and brightness, then restore it. Check the physical panel and Connect after each change.
4. Use the physical dimmer and watch both the panel and group in Home Assistant. The integration listens for local WebSocket updates and refreshes inventory after commands. It also polls every 30 seconds if a message is missed. New individual panels are registered on integration reload.

### Apple Home / HomeKit Bridge

For one Apple Home tile, first test the Connect group light in Home Assistant. Under **Settings → Devices & services → HomeKit Bridge → Configure**, include the group light and exclude its individual panels, any duplicate group helper and the diagnostic sensors.

If the group responds only at polling intervals, compare the integration diagnostics field `websocket_panel_updates` before and after moving the wall dimmer. It counts recognized panel messages since setup or reload. One dimmer change can update several panels. The count does not identify the source of a change.

## Repository Structure

```
ha-unifi-connect-lighting/
├── custom_components/unifi_connect_lighting/  # HA integration
├── docs/                                     # API capture and developer guidance
├── scripts/                                  # API discovery and package builder
├── tests/
│   ├── unit/                                 # Offline transport and schema tests
│   └── ha/                                   # HA config flow and lifecycle tests
├── .vscode/                                  # Shared IDE configuration and tasks
├── .github/workflows/                         # Build, PR checks and manual releases
├── hacs.json                                  # HACS metadata
└── pyproject.toml                             # Ruff and pytest settings
```

## Build and Test

**Windows with Python 3.15** — Follow the [PowerShell and VS Code setup](CONTRIBUTING.md#windows-and-powershell) to run unit tests, lint and build the ZIP with your installed Python. You can leave the Home Assistant runtime tests to GitHub Actions.

With a virtual environment active, run these commands from the repository root using Python 3.12 or later.

```sh
python -m pip install -r requirements-dev.txt
python -m ruff check .
python -m ruff format --check .
python -m unittest discover -s tests/unit -v
python scripts/build.py
```

### Home Assistant integration tests

To reproduce the GitHub Actions environment locally, use a separate Linux or WSL environment with Python 3.14 (at least 3.14.2). Activate that environment before installing the Home Assistant test dependencies.

```sh
python -m pip install -r requirements-ha-test.txt
python -m pytest tests/ha -q
```

The [Build and Test workflow](.github/workflows/build-tests.yml) runs for pushes, PRs targeting `main`, and manual dispatches. It tests the transport and discovery code on Python 3.12, 3.13 and 3.14, checks lint/format, runs Home Assistant integration tests on Python 3.14, and produces a versioned installable ZIP artifact only after tests pass. The aggregate **PR checks** job requires all test and build jobs to succeed. See [contributing](CONTRIBUTING.md) for branch protection and VS Code setup.

GitVersion calculates alpha versions for work branches and stable versions for `main`. The separate [Release workflow](.github/workflows/release.yml) reuses the tested ZIP from the approved main commit. A maintainer must approve publication. HACS installs the integration from the tagged source tree. The attached ZIP is for manual extraction into the Home Assistant configuration directory. See the [release guide](docs/releases.md).

## Documentation & Usage

- [Developer and VS Code setup](CONTRIBUTING.md)
- [Connect API discovery and hardware validation](docs/api-discovery.md)
- [Design and HomeKit entity mapping](docs/design.md)
- [Changelog](CHANGELOG.md)

## License

[MIT](LICENSE). The project is independently maintained and is not affiliated with Ubiquiti or Home Assistant. The local authentication and discovery approach was informed by [iamslan/ha-unifi-connect](https://github.com/iamslan/ha-unifi-connect), licensed under MIT.
