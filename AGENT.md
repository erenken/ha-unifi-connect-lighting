# UniFi Connect Lighting contributor guide

Read [AGENTS.md](AGENTS.md) for the detailed repository instructions.

Keep commands local, preserve device identifiers and mock all physical devices. Add a single-line
Unreleased entry to CHANGELOG.md.

## Verification

Run the Ruff, unittest, integration and ZIP checks in AGENTS.md. The release workflow versions
verified files and opens a metadata sync PR. Reserve work/release-sync-* for automation.

## Pull requests

Use a branch named `work/<description>` and target `main`. Dependabot may use its own branches. Keep
documentation and tests with the change. Run
`npx --yes markdownlint-cli2@0.25.0 "**/*.md" ".github/**/*.md"` before submitting. Wait for all
required checks and resolve review conversations. Leave merges, tags and production releases to the
maintainer and configured automation.
