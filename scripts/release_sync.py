"""Roll a published stable release into a PR based on its exact tested source."""

import argparse
import json
import re
import time

from scripts.build import ROOT, VERSION, release_notes
from scripts.pr_validation import api, verified_run
from scripts.versioning import CHANGELOG, MANIFEST, git, release_source

PREFIX = "work/release-sync-"
MANIFEST_PATH = MANIFEST.relative_to(ROOT).as_posix()


def metadata(tag: str, source: str) -> tuple[str, str]:
    """Read the two files from a stable tag anchored to this source."""
    version = tag.removeprefix("v")
    if tag != "v" + version or "-" in version or not VERSION.fullmatch(version):
        raise ValueError("Expected a stable release tag")
    if release_source(tag) != source or git("rev-parse", f"{tag}^") != source:
        raise ValueError("Release source differs from the PR base")
    manifest = git("show", f"{tag}:{MANIFEST_PATH}")
    log = git("show", f"{tag}:CHANGELOG.md")
    if json.loads(manifest)["version"] != version or not log.startswith("# Changelog\n\n## "):
        raise ValueError("Invalid release metadata")
    release_notes(version, tag, log)
    return manifest + "\n", log.replace("# Changelog\n", "# Changelog\n\n## Unreleased\n", 1) + "\n"


def is_sync(branch: str) -> bool:
    """A branch name alone must never suppress publication."""
    if not branch.startswith(PREFIX):
        return False
    tag = branch.removeprefix(PREFIX)
    if not re.fullmatch(r"v[0-9]+\.[0-9]+\.[0-9]+", tag):
        return False
    if not git("tag", "--list", tag):
        return False
    source = git("rev-parse", "HEAD^1")
    if release_source(tag) != source:
        return False
    manifest, log = metadata(tag, source)
    paths = git("diff", "--name-only", "--no-renames", source, "HEAD").splitlines()
    return (
        set(paths) <= {"CHANGELOG.md", MANIFEST_PATH}
        and git("diff", "--summary", source, "HEAD") == ""
        and MANIFEST.read_text(encoding="utf-8") == manifest
        and CHANGELOG.read_text(encoding="utf-8") == log
    )


def wait_for_validation(source: str, head: str, tree: str) -> None:
    """Require the successful PR artifact for this exact head and merge tree."""
    for _ in range(60):
        if api("git/ref/heads/main")["object"]["sha"] != source:
            raise ValueError("Main advanced. Do not merge stale release metadata.")
        if verified_run(head, tree):
            return
        runs = api(
            f"actions/workflows/build-tests.yml/runs?event=pull_request&head_sha={head}&per_page=1"
        )["workflow_runs"]
        if runs and runs[0]["conclusion"] in ("failure", "cancelled", "timed_out"):
            raise ValueError("Release metadata PR checks failed")
        time.sleep(10)
    raise TimeoutError("No successful validation for the release metadata PR")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("classify", "prepare", "wait"))
    parser.add_argument("ref")
    args = parser.parse_args()
    if args.action == "classify":
        print("sync" if is_sync(args.ref) else "stable")
    elif args.action == "prepare":
        source = git("rev-parse", "HEAD")
        if git("status", "--porcelain") or api("git/ref/heads/main")["object"]["sha"] != source:
            raise ValueError("Expected a clean checkout of current main")
        manifest, log = metadata(args.ref, source)
        MANIFEST.write_text(manifest, encoding="utf-8")
        CHANGELOG.write_text(log, encoding="utf-8")
    else:
        wait_for_validation(args.ref, git("rev-parse", "HEAD"), git("rev-parse", "HEAD^{tree}"))


if __name__ == "__main__":
    main()
