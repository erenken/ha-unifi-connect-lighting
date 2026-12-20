# Changelog

## Unreleased

## 0.2.3 — 2026-12-20

- Check branch names and Markdown on pull requests.

## 0.2.2 — 2026-12-19

- Choose enabled Connect presets as effects on the Home Assistant group light.

## 0.2.1 — 2026-12-19

- Sync the changelog and manifest to main after each stable release.

## 0.2.0 — 2026-12-19

- Control ULED-AC panels and groups locally with on/off and brightness.
- Monitor panel power and UDIM-AC connectivity in Home Assistant.
- Run Connect presets from group buttons or the **Lighting preset** dropdown.
- Follow panel and wall dimmer changes with the **Matching preset** sensor.
- Control both panels from one Apple Home tile through HomeKit Bridge.
- Recover automatically after a UniFi Connect restart.
- Install or update through HACS and restart Home Assistant.

## 0.2.0-alpha.3 — 2026-12-19

- Add a **Lighting preset** dropdown to eligible group devices alongside the
  existing Run buttons. It follows panel updates from Connect and the physical
  dimmer.
- Confirmed the Run buttons and matching preset sensor work in Home Assistant
  with `v0.2.0-alpha.2`. Live testing of the dropdown is pending.

### Test the preset dropdown after upgrading

Update through HACS and restart Home Assistant with the existing integration
entry. On the group device, select a known preset and check the panels. Adjust
brightness with the wall dimmer and verify that the dropdown follows the new
settings without running a preset again. The existing Run buttons and group
light should still work.

## 0.2.0-alpha.2 — 2026-12-19

- Add a Run button to the group device for each enabled Connect preset targeting
  exactly its supported panels. The request was verified through capture replay.
  Live button testing is pending.

### Test the Run buttons after upgrading

Update through HACS and restart Home Assistant. Keep your existing
configuration. Open a lighting group and press **Run** for a known safe preset.
Check both the lights and **Matching preset**. No schedule changes or extra
HomeKit accessories are required.

## 0.2.0-alpha.1 — 2026-12-19

- Discover Connect automations and show their names and enabled states in Home
  Assistant.
- Show the current matching preset for each eligible lighting group using
  per-panel power and brightness. Automation discovery is read-only and
  independent of light availability.
- Verified installation of `v0.1.0-alpha.1` through HACS as a custom repository.
- Show the latest GitHub version in the README, including prereleases.
- Calculate versions with GitVersion and reuse the tested main build for
  approved releases.

### Upgrade test from v0.1.0-alpha.1

Update the existing installation through HACS and restart Home Assistant. Keep
the current integration entry and HomeKit Bridge settings. Verify that the group
light, individual panels and power readings still work. Check the automation
count against Connect, then run a known lighting preset in Connect and check the
group's **Matching preset** sensor. Automation discovery is awaiting live
validation. This version cannot run automations or change schedules.

## 0.1.0-alpha.1 — 2026-12-19

- Update panel and group lights from local Connect WebSocket events, with
  automatic reconnection and periodic inventory polling.
- Discover Connect groups automatically and expose one enabled dimmable light
  per group of supported ULED-AC panels. Group commands use the verified
  individual panel requests.
- Register each UDIM-AC as a device with a connectivity sensor. Physical button
  events remain unverified.
- Show specific setup errors for console redirects and certificate verification
  failures.
- Enable ULED-AC lights and supported power sensors by default. Upgrade earlier
  integration-disabled entities while preserving manual choices.
- Recognize ULED-AC and UDIM-AC inventory records by Connect 3.24.33 product
  name.
- Support explicit HTTP alongside verified HTTPS and the optional certificate
  verification override.
- Work-branch alpha ZIPs, automatic version preparation and an approval-gated
  release workflow with version checks and generated notes.
- Local LED panel icons for Home Assistant and HACS, included in manual
  installations.
- Initial local UniFi OS authentication, Connect v2 inventory discovery and
  reauthentication.
- Candidate LED-panel and dimmer inventory counts; restricted diagnostics.
- Home Assistant configuration flow, HACS metadata, manual-install ZIP and
  standalone discovery script.
- Offline unit tests, HA integration tests, VS Code tasks, GitHub build and PR
  checks.
- Documented planned lights, physical dimmer triggers and Connect automation
  controls, including HomeKit Bridge mapping.
