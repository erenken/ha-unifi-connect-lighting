# Releases

## Version policy

The reviewed `custom_components/unifi_connect_lighting/manifest.json` is the source of truth. Use a SemVer subset accepted by Python version parsers and Home Assistant. Keep the spelling identical in the manifest, changelog and ZIP filename. Only the Git tag adds a lowercase `v`.

| Stage | Manifest example | GitHub |
|---|---|---|
| Alpha | `0.1.0-alpha.1` | Prerelease |
| Beta | `0.1.0-beta.1` | Prerelease |
| Release candidate | `0.1.0-rc.1` | Prerelease |
| Stable | `0.1.0` | Release |

Increment the final number within a stage. Python tools may display these as `0.1.0a1`, `0.1.0b1` and `0.1.0rc1`. Use patch increments for fixes and minor increments for features. Document breaking changes and bump the minor version during 0.x, then the major version from 1.0 onward.

Pushes and PRs from `work/*` use the manifest's numeric base and the build workflow run number, for example `0.1.0-alpha.42`. Only the packaged manifest changes. These are disposable CI artifacts, independent of published prerelease numbering. Run `python scripts/build.py --preview 42` locally to reproduce that layout. Use a new target base when starting the next development cycle.

## One-time GitHub setup

- Apply the [main branch rules](../CONTRIBUTING.md#recommended-repository-rule). Require **PR checks** from GitHub Actions.
- Create a `release` environment restricted to the `main` branch. Set required reviewers to the maintainers. For a solo maintainer, allow self-review. Without an environment reviewer rule, manual dispatch and the approval checkbox are the only human gate.
- Protect `v*` tags against updates and deletion. Allow the release workflow to create new tags.

## Publish a reviewed version

1. On a work branch, update the manifest and put a single heading like `## 0.1.0-alpha.1 — 2026-12-19` at the top of the changelog with user-facing notes. Replace `Unreleased` only when preparing a release. Record tested models and firmware, limitations and migration steps. Keep unverified devices labeled as candidates. Require real hardware evidence for every support claim.
2. Run the [test suite](../README.md#build-and-test) and `python scripts/build.py --release-tag v0.1.0-alpha.1` with the chosen tag. Inspect the ZIP and `dist/notes.md`. This command performs no Git or network operations.
3. After PR review and merge, choose **Actions → Release → Run workflow**, select `main`, enter the exact tag and confirm approval. Review the new validation run and approve the environment deployment.
4. The workflow checks that the tested commit is still current, rejects existing release names and tags, and publishes the tested ZIP with changelog and generated GitHub notes. If publishing fails after tag creation, inspect the tag, draft and artifacts before recovery. Never move an existing tag or blindly retry.
5. Verify the release in a clean Home Assistant installation using HACS. Select the published version, restart and confirm the installed manifest matches the tag without `v`. HACS uses the tagged component directory, so keep `zip_release` disabled. For manual installation, extract the ZIP at the configuration root.

See [HACS integration requirements](https://www.hacs.xyz/docs/publish/integration/) and [Home Assistant brand images](https://contributors.home-assistant.io/core/integrations/brands/). The offline repository checks cover the source layout, metadata and local icons. A live HACS install requires a published version.
