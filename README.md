[![Build and Test](https://github.com/erenken/ha-unifi-connect-lighting/actions/workflows/build-tests.yml/badge.svg)](https://github.com/erenken/ha-unifi-connect-lighting/actions/workflows/build-tests.yml) [![HACS Custom](https://img.shields.io/badge/HACS-Custom-orange.svg)](https://github.com/hacs/integration) [![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

# UniFi Connect Lighting

A local [Home Assistant](https://www.home-assistant.io/) custom integration for [UniFi Connect](https://ui.com/) LED lighting, dimmer switches and automations. Designed to expose native Home Assistant entities that can also be selected in [HomeKit Bridge](https://www.home-assistant.io/integrations/homekit/).

> **Development status — 0.1.0-alpha.1 (read-only).** The first target is UniFi Connect 3.24.33 on a UDM console. Authentication and device inventory discovery are implemented, but have not been tested against physical hardware. Lighting, dimmer events and automation control require verified API captures. No device writes are performed by this alpha; do not install it expecting operational lights yet.

## Requirements

- Home Assistant 2026.8 or later (development target; CI tests 2026.12.2).
- A locally reachable UniFi OS console running Connect; an adopted light or dimmer.
- A dedicated local-only UniFi account with the minimum permissions needed to read Connect devices. Cloud-only accounts and MFA flows are not supported.
- A trusted HTTPS certificate, or an explicit opt-out for a self-signed console on a trusted LAN.

## Devices & entity roadmap

| Device or feature | Model / entity | Status | HomeKit goal |
|---|---|---|---|
| AC LED panel | ULED-AC / `light` | Candidate discovery; control pending | Dimmable light |
| PoE LED panel | ULED-AT / `light` | Candidate discovery; untested | Dimmable light |
| AC dimmer | UDIM-AC / device triggers; `light` if controllable | Candidate discovery; events/control pending | Programmable switch or dimmable accessory |
| PoE dimmer | UDIM-AT / device triggers | Candidate discovery; untested | Programmable switch |
| Connect automation | `button` for Run; `switch` for enable/disable if supported | API discovery pending | Switch accessory for each supported action |
| Discovery diagnostics | `sensor` | Implemented (candidate counts only) | Exclude from bridge |

Candidate matching uses explicit model names; identifiers and schema still need to be confirmed on real Connect hardware. Existing Connect displays, chargers, or networking devices are not targets.

## Installation

For development/testing only. No stable release has been published.

### HACS (custom repository)

Once the integration branch is available on your selected version:

1. Open **HACS** in Home Assistant, open the menu and choose **Custom repositories**.
2. Add `https://github.com/erenken/ha-unifi-connect-lighting` as category **Integration**.
3. Install **UniFi Connect Lighting**, choosing the development version/branch if available.
4. Restart Home Assistant.

### Manual

Copy `custom_components/unifi_connect_lighting/` to your Home Assistant configuration's `custom_components/` directory, or extract the CI preview ZIP into the configuration directory. Restart Home Assistant.

### Configuration

Under **Settings → Devices & services → Add integration**, search for **UniFi Connect Lighting**. Enter the local console hostname or HTTPS origin and credentials. Certificate verification is on by default; only disable it for a trusted local console after understanding the risk. The integration validates the device-list request during setup and polls every 30 seconds.

Home Assistant will create two diagnostic inventory-count sensors. If the counts are unexpected, download the integration's diagnostics and compare its schema with the Connect UI. See [API discovery](docs/api-discovery.md).

### Apple Home / HomeKit Bridge

Native Home Assistant light entities can be bridged as dimmable lights, runnable button entities as switch accessories, and device triggers as programmable switches. The physical dimmer's exact capabilities depend on what Connect reports. After those features are implemented, use **Settings → Devices & services → HomeKit Bridge → Configure** to include the desired entities/devices and exclude the alpha's diagnostic sensors. No additional HomeKit-specific protocol is needed.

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
├── .github/workflows/build-tests.yml           # Build, test and PR checks
├── hacs.json                                  # HACS metadata
└── pyproject.toml                             # Ruff and pytest settings
```

## Build and Test

From the repository root with Python 3.12+:

```sh
python -m pip install -r requirements-dev.txt
python -m ruff check .
python -m ruff format --check .
python -m unittest discover -s tests/unit -v
python scripts/build.py
```

For real Home Assistant lifecycle tests, use Python 3.14.2+ and install the official matching fixture package:

```sh
python -m pip install -r requirements-ha-test.txt
python -m pytest tests/ha -q
```

The [Build and Test workflow](.github/workflows/build-tests.yml) runs for pushes, PRs targeting `main`, and manual dispatches. It tests the transport and discovery code on Python 3.12, 3.13 and 3.14, checks lint/format, runs Home Assistant integration tests on Python 3.14, and produces a versioned installable ZIP artifact only after tests pass. The aggregate **PR checks** job requires all test and build jobs to succeed. See [contributing](CONTRIBUTING.md) for branch protection and VS Code setup.

No automatic public releases, tags, or writes to a controller are configured.

## Documentation & Usage

- [Developer and VS Code setup](CONTRIBUTING.md)
- [Connect API discovery and hardware validation](docs/api-discovery.md)
- [Design and HomeKit entity mapping](docs/design.md)
- [Changelog](CHANGELOG.md)

## License

[MIT](LICENSE). The project is independently maintained and is not affiliated with Ubiquiti or Home Assistant. The local authentication and discovery approach was informed by [iamslan/ha-unifi-connect](https://github.com/iamslan/ha-unifi-connect), licensed under MIT.
