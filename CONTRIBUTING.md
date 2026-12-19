# Contributing

## Contributor setup

Clone the repository or fork it on GitHub. Maintainers can work from the shared
repository; external contributors should fork and open a PR.

### Windows and PowerShell

Python 3.15 works for local unit tests, linting and ZIP builds. Use the
[Python Install Manager](https://www.python.org/downloads/windows/) and run
`py --version` to check your default Python version.

If you already have the repository open in VS Code, skip the clone commands and
open **Terminal → New Terminal**. Otherwise, clone the project in PowerShell.

```powershell
New-Item -ItemType Directory -Force C:\Workspaces\myNOC | Out-Null
Set-Location C:\Workspaces\myNOC
git clone https://github.com/erenken/ha-unifi-connect-lighting.git
Set-Location ha-unifi-connect-lighting
code .
```

From the repository root, create the project environment using your default
Python. Skip the first command if `.venv` already exists.

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe --version
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
```

The first command creates a local `.venv` folder in Explorer. Git ignores it.
The commands below use the project's Python directly, so you can run them
without activating the environment.

```powershell
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m ruff format --check .
.\.venv\Scripts\python.exe -m unittest discover -s tests/unit -v
.\.venv\Scripts\python.exe scripts/build.py
```

### VS Code

1. Install the recommended Microsoft Python extension if needed.
2. Press **Ctrl+Shift+P** and choose **Python: Select Interpreter**.
3. Choose the entry marked `.venv`. If it is missing, choose **Enter interpreter
   path** and browse to `.\.venv\Scripts\python.exe`.
4. On Windows, choose **Terminal → Run Task → Set up Home Assistant imports for
   Pylance**. Run this once after creating or rebuilding `.venv`. If import
   warnings persist, press **Ctrl+Shift+P** and run **Developer: Reload
   Window**.
5. Open **Terminal → Run Task** and choose **Unit tests**, **Lint** or **Build
   integration ZIP**.

The setup task downloads Home Assistant and Voluptuous into `.venv/ha-analysis`.
Pylance reads the source there for imports and autocomplete. The task leaves the
interpreter's runtime dependencies unchanged. Keep the Home Assistant version in
`.vscode/tasks.json` aligned with `requirements-ha-test.txt`.

GitHub Actions runs the Home Assistant integration tests for every PR targeting
`main`. The **HA integration tests** task requires a separate
[Home Assistant test setup](README.md#home-assistant-integration-tests). You can
leave that step to CI on Windows.

### macOS and Linux

From the repository root, run `python3 -m venv .venv` once, then
`source .venv/bin/activate` in each new terminal. Follow
[Build and Test](README.md#build-and-test) to install dependencies and run the
checks.

## Workflow

1. Update `main` and create a branch, e.g. `git switch -c work/ule-dimming`.
2. Make changes and update tests and documentation. Add new Markdown bullets
   under `## Unreleased` at the top of `CHANGELOG.md`. The release tool compares
   them with the previous stable source and dates the new section in the tag.
   After publication, a checked PR updates the manifest and changelog on
   `main` and restores an empty `## Unreleased` section.
3. Run the lint, formatting, unit test and build commands above or follow
   [Build and Test](README.md#build-and-test).
4. Push the branch and open a PR targeting `main`. Discuss protocol evidence and
   the test plan.
5. Review **PR checks**, the release notes and evidence for hardware claims
   before merging. Ordinary merges authorize a stable release, including
   documentation and CI changes. Reserve `work/release-sync-*` for the
   automated metadata PR, which does not publish another release.

Pushes to `work/*` produce untested ZIPs. Open a PR to run the full suite on the
proposed merge, or manually run **Build and Test** for a branch. Main verifies
the tested Git tree before reusing PR results. See the
[release guide](docs/releases.md).

### Recommended repository rule

In GitHub Settings → Rules → Rulesets, target `main` with an active branch
ruleset:

- Require a pull request before merging.
- Require status check **PR checks** (select the GitHub Actions check after its
  first run).
- Require branches to be up to date before merging.
- Block force pushes and deletion of `main`.

Maintainers can decide whether to require additional independent approvals. The
workflow defines the status check; a repository ruleset is a separate GitHub
setting.

## Tests and privacy

Use synthetic or manually sanitized fixtures. Never commit credentials, cookies,
session/CSRF tokens, HAR files, private names, addresses, device IDs, Home
Assistant storage or controller backups. Keep a fixture's relevant schema and
use consistent fake IDs. Do not run physical device writes in CI. See
[API discovery](docs/api-discovery.md).

## Release process

Merging a regular PR into `main` triggers publication after validation. See the
[release guide](docs/releases.md) for setup, version calculation and recovery.
