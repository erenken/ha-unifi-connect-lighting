# Releases

## Which action publishes a version?

| Event | Result |
| --- | --- |
| Push to `work/*` | Untested ZIP in Actions. No tag or GitHub release. |
| Open or update a PR into `main` | Run **Repository checks**, **PR checks** and ZIP packaging. |
| Run **Build and Test** manually | Full validation and a ZIP artifact. |
| Merge an ordinary PR into `main` | Publish after validation. |
| Merge the verified metadata PR | Update files without another release. |

Documentation and workflow changes count as releases. Review the
user-facing notes, tested firmware and hardware claims before merging. Keep
unverified support clearly marked. A direct push without a corresponding merged
PR fails the release source check.

## Repository settings

1. Keep the [main ruleset](../CONTRIBUTING.md#recommended-repository-rule)
   active with up-to-date branches. Require **Repository checks** and
   **PR checks** from GitHub Actions. Protect `v*` tags against updates and deletion.
2. In **Settings → Environments → release**, keep deployments restricted to the
   `main` branch. The PR merge authorizes publication. A separate reviewer
   gate would pause the publish job for approval.
3. Restrict the work branch environment named in
   [release.yml](../.github/workflows/release.yml) to trusted `work/*` branches.
   Add patterns for deeper paths as needed.
4. Check that Actions can create tags and releases using the publish job's
   repository token. The validation jobs have read access only.
5. Create a fine-grained personal access token for this repository only with
   **Pull requests** set to **Read and write**. Store it as the environment
   secret `RELEASE_PR_TOKEN` in **Settings → Environments → release**.
   The workflow checks for the secret before stable publication. Only the
   step opening the PR uses it to call GitHub. This lets the PR checks start
   without the [workflow approval required for the built-in token](https://docs.github.com/en/actions/concepts/security/github_token#when-github_token-triggers-workflow-runs).
   Keep merge commits enabled. Additional review requirements still apply.

## Versioning and HACS

Starting from v0.2.0, GitVersion.Tool 6.8.2 calculates the next
numeric version using [GitVersion.yml](../GitVersion.yml). The default increment
is patch. Include `+semver: minor` or `+semver: major` in commit messages
reaching main to request a larger bump. Only tags have the lowercase `v` prefix.

The release workflow calls **Build and Test**. For a two-parent merge, it checks
the successful PR run for the second parent and compares the tested Git tree
recorded in the artifact name with the merged tree. The ZIP is built from the
current source. Different files, missing evidence, squash merges and rebases
trigger the full suite.

The workflow stages the version and dated notes in a clean checkout. It checks
the ZIP against the staged component. The publisher creates a commit with only
the manifest and changelog changes and pushes the tag. Its parent is the
validated commit. HACS reads the tagged component directly, so keep
`zip_release` disabled. Prereleases leave both source branches unchanged.

For subsequent versions, GitVersion runs in a disposable clone with a local
reference for the last stable version on its tested source parent.
The dated stable changelog carries
forward the last stable tag's history and adds new bullets since its source.
With no new bullets the commit subject is used. GitHub also generates release
notes.

## Stable metadata sync

After publishing, the workflow opens a PR from `work/release-sync-vX.Y.Z`
based on the released source. It copies the tagged manifest and dated
changelog, adding an empty `## Unreleased` above the latest release.
The normal **PR checks** run on this new tree. The workflow verifies the
successful build artifact, checks that `main` is still at the released source
and requests a merge pinned to the tested PR head. It then removes the branch.

The built-in token performs the merge. If a maintainer merges manually and
triggers the release workflow, it skips publication only for a sync branch
whose base and files match the expected update from the stable tag.

If the sync fails after publication, inspect the metadata PR and rerun
**only the failed jobs** while `main` is unchanged. The job reuses the same
commit and open PR. If `main` advanced, close the stale PR and let the next
stable release carry forward the published history. Never rebase a stale
metadata PR or rerun publication to repair it.

## Checking the next version and recovering a failed release

Fetch current tags with `git fetch origin main --tags`. Run
`python -m scripts.versioning` on a new commit to see the proposed tag. Once a
stable tag exists, install the pinned tool with
`dotnet tool install --global GitVersion.Tool --version 6.8.2` or supply
`--gitversion PATH`. Checking the version leaves your working tree and GitHub
releases unchanged.

Publication is serialized. A branch that moves before tagging fails the final
source check. If validation fails, fix the change through the normal PR process.
If publication fails after creating a tag, inspect its source, draft release and
artifact before completing the existing release. Never move a published tag.
Verify the release ZIP and tagged manifest before recommending a HACS upgrade.
