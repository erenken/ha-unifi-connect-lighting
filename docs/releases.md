# Releases

## Version policy

The reviewed `custom_components/unifi_connect_lighting/manifest.json` is the source of truth. Use a SemVer subset accepted by Python version parsers and Home Assistant. Keep the spelling identical in the manifest, changelog and ZIP filename. Only the Git tag adds a lowercase `v`.

| Stage | Manifest example | GitHub |
|---|---|---|
| Alpha | `0.1.0-alpha.1` | Prerelease |
| Beta | `0.1.0-beta.1` | Prerelease |
| Release candidate | `0.1.0-rc.1` | Prerelease |
| Stable | `0.1.0` | Release |

Python tools may display prereleases as `0.1.0a1`, `0.1.0b1` and `0.1.0rc1`. Use patch increments for fixes and minor increments for features. Document breaking changes and bump the minor version during 0.x, then the major version from 1.0 onward.

## Automatic release preparation

Add user-facing notes under a single `## Unreleased` heading at the top of `CHANGELOG.md` as changes land. Leave the manifest version alone. Before preparing a release, review the hardware claims and note tested firmware, limitations and any migration steps.

Run the following from the repository root with the project environment active. On Windows you can replace `python` with `.\.venv\Scripts\python.exe`.

```powershell
python -m scripts.versioning
```

This previews the next tag from the manifest and local Git tags without changing files. Use **Terminal → Run Task → Preview next release version** in VS Code for the same preview. Fetch tags first if the clone is out of date.

| Starting point | Options | Proposed tag |
|---|---|---|
| Initial manifest `0.1.0-alpha.1`, no tags | Default | `v0.1.0-alpha.1` |
| Published `v0.1.0-alpha.1` | Default | `v0.1.0-alpha.2` |
| Published `v0.1.0-alpha.2` | `--channel beta` | `v0.1.0-beta.1` |
| Published `v0.1.0-beta.1` | `--channel rc` | `v0.1.0-rc.1` |
| Published `v0.1.0-rc.1` | `--channel stable` | `v0.1.0` |
| Published `v0.1.0` | Default | `v0.1.1-alpha.1` |
| Published `v0.1.0` | `--bump minor` | `v0.2.0-alpha.1` |

If the manifest is already ahead of all tags, preparation keeps that staged version. Use `--bump patch`, `--bump minor` or `--bump major` to select a new base. Each new base starts at alpha.1 unless you specify a channel. The tool does not infer breaking changes from commit messages.

Choose one preparation mode after previewing. Pass the same channel or bump options to that command.

- **Local only** — On a `work/*` branch run `python -m scripts.versioning --apply`. It updates the manifest, dates the changelog and builds the matching ZIP and notes in `dist/`. No GitHub access is needed.
- **Open a PR** — From a clean checkout at the latest `main` with GitHub CLI signed in, run `python -m scripts.versioning --pr`. It fetches tags, creates a `work/release-v…` branch, prepares the files, commits and pushes that branch, and opens a PR targeting `main`. This mode is for future cycles with pending notes. If you already used `--apply`, submit that branch through the normal PR process.

Neither mode creates a tag, merges a PR or publishes a release. The changelog records the preparation date. Adjust it in review if publication is delayed.

Pushes and PRs from `work/*` use the manifest's numeric base and the build workflow run number, for example `0.1.0-alpha.42`. Only the packaged manifest changes. These are disposable CI artifacts, independent of published prerelease numbering. Run `python scripts/build.py --preview 42` locally to reproduce that layout. Use a new target base when starting the next development cycle.

## One-time GitHub setup

- Apply the [main branch rules](../CONTRIBUTING.md#recommended-repository-rule). Require **PR checks** from GitHub Actions.
- Create a `release` environment restricted to the `main` branch. Set required reviewers to the maintainers. For a solo maintainer, allow self-review. Without an environment reviewer rule, manual dispatch and the approval checkbox are the only human gate.
- Protect `v*` tags against updates and deletion. Allow the release workflow to create new tags.

## Publish a reviewed version

1. Prepare the version as above. Run `python -m scripts.versioning --check` to verify that the manifest and dated changelog agree and that the proposed tag is newer than all supported local version tags.
2. Run the [test suite](../README.md#build-and-test) and review the prepared ZIP and `dist/notes.md`. PR builds remain numbered development previews.
3. After PR review and merge, choose **Actions → Release → Run workflow**, select `main` and confirm the hardware and publication checkbox. The workflow fetches tags and derives the exact release tag from the reviewed manifest. Inspect the resolved tag and validation results before approving the environment deployment.
4. The workflow checks that the tested commit is still current, rejects existing release names and tags, and publishes the tested ZIP with changelog and generated GitHub notes. If publishing fails after tag creation, inspect the tag, draft and artifacts before recovery. Never move an existing tag or blindly retry.
5. Verify the release in a clean Home Assistant installation using HACS. Select the published version, restart and confirm the installed manifest matches the tag without `v`. HACS uses the tagged component directory, so keep `zip_release` disabled. For manual installation, extract the ZIP at the configuration root.

See [HACS integration requirements](https://www.hacs.xyz/docs/publish/integration/) and [Home Assistant brand images](https://contributors.home-assistant.io/core/integrations/brands/). The offline repository checks cover the source layout, metadata and local icons. A live HACS install requires a published version.
