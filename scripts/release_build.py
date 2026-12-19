"""Stage a release in a disposable Actions checkout after validation."""

import argparse
import json
import os
import re
from collections import Counter
from datetime import date
from pathlib import Path
from zipfile import ZipFile

from scripts.build import COMPONENT, ROOT, build, component_files, package_version, release_notes
from scripts.versioning import (
    CHANGELOG,
    CHANNELS,
    MANIFEST,
    checked_tag,
    git,
    prepare,
    proposal,
    release_source,
)


def validate_target(event: str, ref: str, channel: str) -> None:
    if event == "push" and ref == "refs/heads/main" and channel == "stable":
        return
    if (
        event == "workflow_dispatch"
        and ref.startswith("refs/heads/work/")
        and channel in ("alpha", "beta", "rc")
    ):
        return
    raise ValueError(
        "Stable releases require a main push. Prereleases require manual work/* dispatch."
    )


def changes(log: str, previous: str, subject: str) -> str:
    """Take only new Unreleased entries, with a fallback for maintenance merges."""

    def entries(text):
        match = re.search(r"^## Unreleased[ \t]*\n(.*?)(?=^## |\Z)", text, re.M | re.S)
        return re.findall(r"^- .+$", match[1], re.M) if match else []

    old = Counter(entries(previous))
    added = []
    for item in entries(log):
        if old[item]:
            old[item] -= 1
        else:
            added.append(item)
    return "\n".join(added) or f"- {subject}"


def release_log(stable: str | None) -> str:
    source = CHANGELOG.read_text(encoding="utf-8")
    if stable:
        tag = "v" + stable
        previous = git("show", f"{release_source(tag)}:CHANGELOG.md")
        history = git("show", f"{tag}:CHANGELOG.md")
    else:
        previous = ""
        history = re.sub(r"^## Unreleased[ \t]*\n.*?(?=^## |\Z)", "", source, flags=re.M | re.S)
    notes = changes(source, previous, git("log", "-1", "--format=%s"))
    return f"# Changelog\n\n## Unreleased\n\n{notes}\n\n{history.removeprefix('# Changelog').strip()}\n"


def stage(output: Path, channel: str, executable: str) -> str:
    validate_target(os.environ["GITHUB_EVENT_NAME"], os.environ["GITHUB_REF"], channel)
    if git("rev-parse", "HEAD") != os.environ["GITHUB_SHA"] or git("status", "--porcelain"):
        raise ValueError("Release staging requires a clean checkout at the event SHA")
    version, stable = proposal(channel, executable)
    _, manifest, log = prepare(
        MANIFEST.read_text(encoding="utf-8"), release_log(stable), version, date.today()
    )
    tag = checked_tag(version, log, stable)
    MANIFEST.write_text(manifest, encoding="utf-8")
    CHANGELOG.write_text(log, encoding="utf-8")
    build(output, tag=tag)
    verify(output, version, log)
    (output / "manifest.json").write_bytes(MANIFEST.read_bytes())
    (output / "CHANGELOG.md").write_bytes(CHANGELOG.read_bytes())
    return tag


def verify(output: Path, version: str, log: str) -> Path:
    if json.loads((COMPONENT / "manifest.json").read_bytes())["version"] != package_version(
        version
    ):
        raise ValueError("Manifest version mismatch")
    if (output / "notes.md").read_text(encoding="utf-8") != release_notes(
        version, "v" + version, log
    ):
        raise ValueError("Artifact notes differ from CHANGELOG.md")
    path = output / f"{COMPONENT.name}-{version}.zip"
    with ZipFile(path) as archive:
        files = {p.relative_to(ROOT).as_posix(): p for p in component_files()}
        if sorted(archive.namelist()) != sorted(files) or any(
            archive.read(name) != source.read_bytes() for name, source in files.items()
        ):
            raise ValueError("ZIP contents differ from the reviewed source")
    return path


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--channel", choices=CHANNELS, required=True)
    parser.add_argument("--gitversion", required=True)
    args = parser.parse_args()
    tag = stage(ROOT / "dist", args.channel, args.gitversion)
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as stream:
        print(f"tag={tag}", file=stream)
    print(f"Verified {tag} for {os.environ['GITHUB_SHA']}")
