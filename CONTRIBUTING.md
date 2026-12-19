# Contributing

## Development setup

Clone the repository or fork it on GitHub. Maintainers can work from the shared repository; external contributors should fork and open a PR.

### Windows and PowerShell

Python 3.15 works for local unit tests, linting and ZIP builds. Use the [Python Install Manager](https://www.python.org/downloads/windows/) and run `py --version` to check your default Python version.

If you already have the repository open in VS Code, skip the clone commands and open **Terminal → New Terminal**. Otherwise, clone the project in PowerShell.

```powershell
New-Item -ItemType Directory -Force C:\Workspaces\myNOC | Out-Null
Set-Location C:\Workspaces\myNOC
git clone https://github.com/erenken/ha-unifi-connect-lighting.git
Set-Location ha-unifi-connect-lighting
git switch work/initial-integration  # while the initial PR is open
code .
```

From the repository root, create the project environment using your default Python. Skip the first command if `.venv` already exists.

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe --version
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
```

The first command creates a local `.venv` folder in Explorer. Git ignores it. The commands below use the project's Python directly, so you can run them without activating the environment.

```powershell
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m ruff format --check .
.\.venv\Scripts\python.exe -m unittest discover -s tests/unit -v
.\.venv\Scripts\python.exe scripts/build.py
```

### VS Code

1. Install the recommended Microsoft Python extension if needed.
2. Press **Ctrl+Shift+P** and choose **Python: Select Interpreter**.
3. Choose the entry marked `.venv`. If it is missing, choose **Enter interpreter path** and browse to `.\.venv\Scripts\python.exe`.
4. Open **Terminal → Run Task** and choose **Unit tests**, **Lint** or **Build integration ZIP**.

GitHub Actions runs the Home Assistant integration tests for every PR targeting `main`. The **HA integration tests** task requires a separate [Home Assistant test setup](README.md#home-assistant-integration-tests). You can leave that step to CI on Windows.

### macOS and Linux

From the repository root, run `python3 -m venv .venv` once, then `source .venv/bin/activate` in each new terminal. Follow [Build and Test](README.md#build-and-test) to install dependencies and run the checks.

## Workflow

1. Update `main` and create a branch, e.g. `git switch -c work/ule-dimming`.
2. Make changes and update tests and documentation. Add release notes under `## Unreleased` at the top of `CHANGELOG.md`. Create the heading if needed. The release tool fills in the version and date.
3. Run the lint, formatting, unit test and build commands above or follow [Build and Test](README.md#build-and-test).
4. Push the branch and open a PR targeting `main`. Discuss protocol evidence and the test plan.
5. Review the **PR checks** result before merging. No automatic merge or release is configured.

### Recommended repository rule

In GitHub Settings → Rules → Rulesets, target `main` with an active branch ruleset:

- Require a pull request before merging.
- Require status check **PR checks** (select the GitHub Actions check after its first run).
- Require branches to be up to date before merging.
- Block force pushes and deletion of `main`.

Maintainers can decide whether to require additional independent approvals. The workflow defines the status check; a repository ruleset is a separate GitHub setting.

## Tests and privacy

Use synthetic or manually sanitized fixtures. Never commit credentials, cookies, session/CSRF tokens, HAR files, private names, addresses, device IDs, Home Assistant storage or controller backups. Keep a fixture's relevant schema and use consistent fake IDs. Do not run physical device writes in CI. See [API discovery](docs/api-discovery.md).

## Release process

After a successful main push build, fetch the latest tags and main branch with `git fetch origin main --tags`. Use GitHub CLI and `python -m scripts.versioning` to preview the GitVersion tag. Follow the [release guide](docs/releases.md) for automatic PR preparation, hardware verification and approved publication.
