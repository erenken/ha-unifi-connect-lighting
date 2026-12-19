# UniFi Connect Lighting

This repository contains a local Home Assistant integration in
`custom_components/unifi_connect_lighting/`. Read [README.md](README.md) for
supported features and [CONTRIBUTING.md](CONTRIBUTING.md) for environment setup.

## Branches and releases

**Ordinary merges into `main` trigger stable releases**, including documentation
and CI changes. Only the verified release metadata sync is exempt. Reserve
`work/release-sync-*` for automation. Submit PRs from `work/*` to protected `main`.
Get explicit maintainer approval before merging, tagging or publishing.
Wait for **PR checks** to pass. After merging, verify the release and remove
the merged work branch locally and remotely if it still exists.

- Add each release note as a single-line bullet under `## Unreleased` in
  [CHANGELOG.md](CHANGELOG.md). The release script reads bullet lines.
- Let the workflow calculate the version, publish the tagged files and sync
  stable metadata back to main. Never move a published tag. See the
  [release guide](docs/releases.md) for publication and recovery.

## Device behavior and privacy

- Keep communication local to UniFi OS. Preserve verified HTTPS by default.
  Never silently downgrade the connection or disable certificate checks.
- Check [API observations](docs/api-discovery.md) before changing commands.
  Never infer lighting commands from display APIs. If evidence is missing,
  ask for a sanitized capture and confirmation of the resulting device state.
- Keep raw HAR files outside the repository. Never commit credentials,
  cookies, tokens or private device data. Use synthetic identifiers in tests.
- Serialize overlapping writes and never automatically replay a command.
  Use observed panel state for feedback. Dimmer updates and polling must
  never trigger a preset. Preserve entity IDs and the single HomeKit group
  light across upgrades. See [design and acceptance criteria](docs/design.md).

## Verification

Add regression tests for newly observed behavior. Mock the console in tests.
Never send physical device commands from CI. Distinguish automated checks
from live hardware verification when reporting results.

Run from the repository root with the project environment active. In
PowerShell, you can use `.\.venv\Scripts\python.exe` in place of `python`.

```sh
python -m ruff check .
python -m ruff format --check .
python -m unittest discover -s tests/unit -v
python scripts/build.py
```

Run `python -m pytest tests/ha -q` in the Linux or WSL environment with
`requirements-ha-test.txt` installed, or verify the HA job in CI. The Windows
Pylance setup provides editor imports only.

Check changed Markdown with markdownlint. Fix warnings at their source and
report any remaining upstream warnings. Avoid blanket suppressions.
