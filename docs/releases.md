# Releases

## Version policy

GitVersion reads the Git history and [branch rules](../GitVersion.yml) in CI. The reviewed `custom_components/unifi_connect_lighting/manifest.json` must match the calculated release before publication. Use a SemVer subset accepted by Python version parsers and Home Assistant. Keep the spelling identical in the manifest, changelog and ZIP filename. Only the Git tag adds a lowercase `v`.

| Stage | Manifest example | GitHub |
|---|---|---|
| Alpha | `0.1.0-alpha.1` | Prerelease |
| Beta | `0.1.0-beta.1` | Prerelease |
| Release candidate | `0.1.0-rc.1` | Prerelease |
| Stable | `0.1.0` | Release |

Python tools may display prereleases as `0.1.0a1`, `0.1.0b1` and `0.1.0rc1`. Use patch increments for fixes and minor increments for features. Document breaking changes and bump the minor version during 0.x, then the major version from 1.0 onward.

## Automatic release preparation

The first automation builds use a temporary `next-version: v0.2.0` in GitVersion.yml. GitVersion otherwise continues the existing `0.1.0-alpha` series even with a minor increment. Remove the override after the first 0.2.0-series tag on main. Preview numbers are independent of published prerelease numbers.

Add user-facing notes under a single `## Unreleased` heading at the top of `CHANGELOG.md` as changes land. Leave the manifest version alone. Before preparing a release, review the hardware claims and note tested firmware, limitations and any migration steps.

On each push to `work/*`, GitVersion calculates an alpha version. On `main`, it calculates a stable version with patch increments by default. Use `+semver: minor` or `+semver: major` in a commit message that reaches main to request a larger bump. Check the result in the **Build and Test** summary. A work branch version is a preview and does not determine the released version. PR merge checks and manual test runs produce temporary alpha ZIPs numbered by the workflow run.

After changes land on main, wait for the **Build and Test** push run to succeed. Use GitHub CLI with access to Actions artifacts. GitVersion runs on the CI runner, so you can use the existing Python environment on Windows.

```powershell
git fetch origin main --tags
python -m scripts.versioning
```

The preview downloads the successful build for your local `origin/main` and reads its calculated version. The same command is available from **Terminal → Run Task → Preview next release version**. For a main build of `0.2.0`, the default proposal is `v0.2.0`. To prepare a GitHub prerelease, add `--channel alpha`, `--channel beta` or `--channel rc`. The helper increments the number within that channel and rejects regressions.

Choose one preparation mode and use the same channel option, if any.

- **Open a PR** — From a clean checkout at the latest main commit, run `python -m scripts.versioning --pr`. It fetches tags, creates a work branch, updates the manifest and changelog, builds a ZIP, pushes the branch and opens the PR.
- **Prepare files locally** — On a current `work/*` branch, run `python -m scripts.versioning --apply`. It reads the same GitHub artifact, updates the files and builds the ZIP without pushing. Submit the changes through a PR.

Both modes leave merging, tagging and publication for later. The changelog records the preparation date. Adjust it during review if needed.

## One-time GitHub setup

- Apply the [main branch rules](../CONTRIBUTING.md#recommended-repository-rule). Require **PR checks** from GitHub Actions.
- Create a `release` environment restricted to the `main` branch. Set required reviewers to the maintainers. For a solo maintainer, allow self-review. Without an environment reviewer rule, manual dispatch and the approval checkbox are the only human gate.
- Protect `v*` tags against updates and deletion. Allow the release workflow to create new tags.

## Publish a reviewed version

1. Prepare the version as above. Run `python -m scripts.versioning --check` to verify that the manifest and dated changelog agree and that the proposed tag is newer than all supported local version tags.
2. Review the PR and merge after the required checks pass. Wait for **Build and Test** on the resulting main commit. Its package job runs after lint, unit and Home Assistant tests.
3. Choose **Actions → Release → Run workflow**, select `main` and confirm the hardware and publication checkbox. The workflow finds the successful main push for that exact commit and checks the calculated version, dated notes and each file in the ZIP against the reviewed source. If the version changed, prepare an updated PR. If the artifact expired, rerun the original main push build.
4. Check the resolved tag and build link before approving the protected deployment. Publication verifies the artifact digest and current main commit, rejects duplicate releases and tags, then attaches the tested ZIP and combines changelog and generated notes. If publication fails after tag creation, inspect the tag and draft before recovery. Never move an existing tag.
5. Verify the release in a clean Home Assistant installation using HACS. Select the published version, restart and confirm the installed manifest matches the tag without `v`. HACS uses the tagged component directory, so keep `zip_release` disabled. For manual installation, extract the ZIP at the configuration root.

See [HACS integration requirements](https://www.hacs.xyz/docs/publish/integration/) and [Home Assistant brand images](https://contributors.home-assistant.io/core/integrations/brands/). The offline repository checks cover the source layout, metadata and local icons. Installation from the custom repository was verified with `v0.1.0-alpha.1`. Check the upgrade path separately on subsequent releases.
