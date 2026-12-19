# Releases

## Which action publishes a version?

| Event | Result |
| --- | --- |
| Push to `work/*` | Untested ZIP in Actions. No tag or GitHub release. |
| Open or update a PR into `main` | Required **PR checks** and ZIP packaging. |
| Run **Build and Test** manually | Full validation and a ZIP artifact. |
| Merge a PR into protected `main` | Publish automatically after validation. |

Every merge counts, including documentation and workflow changes. Review the
user-facing notes, tested firmware and hardware claims before merging. Keep
unverified support clearly marked. A direct push without a corresponding merged
PR fails the release source check.

## Repository settings

1. Keep the [main ruleset](../CONTRIBUTING.md#recommended-repository-rule)
   active with up-to-date branches and **PR checks** required from GitHub
   Actions. Protect `v*` tags against updates and deletion.
2. In **Settings → Environments → release**, keep deployments restricted to the
   `main` branch. The PR merge authorizes publication. A separate reviewer
   gate would pause the publish job for approval.
3. Restrict the work branch environment named in
   [release.yml](../.github/workflows/release.yml) to trusted `work/*` branches.
   Add patterns for deeper paths as needed.
4. Check that Actions can create tags and releases using the publish job's
   repository token. The validation jobs have read access only.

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
the manifest and changelog changes and pushes **only the tag**. Its parent is
the validated commit. Neither branch receives a version commit. HACS reads the
tagged component directly, so keep `zip_release` disabled. A checkout of main
retains the source manifest and notes. Install from the tag for the exact
release version.

For subsequent versions, GitVersion runs in a disposable clone with a local
reference for the last stable version on its tested source parent. This keeps
release metadata off the main branch. The dated stable changelog carries
forward the last stable tag's history and adds new bullets since its source.
With no new bullets the commit subject is used. GitHub also generates release
notes.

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
