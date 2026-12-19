# Contributing

## Development setup

Clone the repository or fork it on GitHub. Maintainers can work from the shared repository; external contributors should fork and open a PR.

For a Windows checkout under the myNOC workspace, in PowerShell:

```powershell
New-Item -ItemType Directory -Force C:\Workspaces\myNOC | Out-Null
Set-Location C:\Workspaces\myNOC
git clone https://github.com/erenken/ha-unifi-connect-lighting.git
Set-Location ha-unifi-connect-lighting
git switch work/initial-integration  # while the initial PR is open
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt -r requirements-ha-test.txt
code .
```

Use VS Code's **Python: Select Interpreter** to select the repository's `.venv`. The checked-in settings recommend Python, Pylance, Ruff and YAML extensions. The Testing panel discovers offline unit tests; Tasks provides lint, HA integration tests and the build ZIP. Unit tests can also use Python 3.12 or 3.13 without installing the HA fixture package.

On macOS/Linux, activate the virtual environment with `source .venv/bin/activate`.

## Workflow

1. Update `main` and create a branch, e.g. `git switch -c work/ule-dimming`.
2. Make changes and update tests, documentation and changelog.
3. Run `python -m ruff check .`, `python -m ruff format --check .`, `python -m unittest discover -s tests/unit -v`, and `python -m pytest tests/ha -q` (with the HA test dependencies).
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

The version lives in the integration manifest. Development starts at `0.1.0-alpha.1`; increase prerelease versions deliberately. After real device tests and review, a maintainer may tag and publish a GitHub release matching a reviewed manifest version. CI does not publish previews or releases automatically.
