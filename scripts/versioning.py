"""Preview release versions from published tags without modifying the source checkout."""

import argparse
import json
import os
import re
import subprocess
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts.build import COMPONENT, ROOT, VERSION, package_version, release_notes

MANIFEST = COMPONENT / "manifest.json"
CHANGELOG = ROOT / "CHANGELOG.md"
CHANNELS = ("alpha", "beta", "rc", "stable")


def version_key(version: str) -> tuple[int, ...]:
    """Order the supported SemVer subset numerically, including alpha.9 < alpha.10."""
    base, _, suffix = package_version(version).partition("-")
    stage, _, number = suffix.partition(".")
    return (*map(int, base.split(".")), CHANNELS.index(stage or "stable"), int(number or 0))


def latest_version(tags: list[str]) -> str | None:
    versions = [tag[1:] for tag in tags if tag.startswith("v") and VERSION.fullmatch(tag[1:])]
    return max(versions, key=version_key, default=None)


def next_version(base: str, latest: str | None, channel: str = "stable") -> str:
    """GitVersion selects the base. Number only explicitly requested prereleases."""
    if "-" in package_version(base):
        raise ValueError("Expected a stable GitVersion base")
    version = base
    if channel != "stable":
        prefix = f"{base}-{channel}."
        number = int(latest.removeprefix(prefix)) + 1 if latest and latest.startswith(prefix) else 1
        version = prefix + str(number)
    if latest and version_key(version) <= version_key(latest):
        raise ValueError("Select a newer channel or advance the GitVersion base")
    return version


def prepare(manifest: str, log: str, version: str, today: date):
    current = json.loads(manifest)["version"]
    if version_key(version) < version_key(current):
        raise ValueError("Cannot downgrade a staged manifest")
    heading = re.search(r"^## (.*)$", log, re.MULTILINE)
    if not heading or heading[1] not in ("Unreleased", f"{current} — Unreleased"):
        raise ValueError("Add a single ## Unreleased section with notes above previous releases")
    if len(re.findall(r"^## (?:.* — )?Unreleased$", log, re.MULTILINE)) != 1:
        raise ValueError("Resolve duplicate Unreleased sections")
    log = log[: heading.start()] + f"## {version} — {today.isoformat()}" + log[heading.end() :]
    release_notes(version, f"v{version}", log)
    updated, count = re.subn(
        r'("version"\s*:\s*")' + re.escape(current) + '"',
        lambda match: match[1] + version + '"',
        manifest,
    )
    if count != 1:
        raise ValueError("Expected a single manifest version")
    return version, updated, log


def checked_tag(version: str, log: str, latest: str | None) -> str:
    tag = f"v{version}"
    release_notes(version, tag, log)
    if latest and version_key(version) <= version_key(latest):
        raise ValueError("Release must be newer than every existing version tag")
    return tag


def git(*args: str) -> str:
    return subprocess.check_output(["git", *args], cwd=ROOT, encoding="utf-8").strip()


FIRST_STABLE = "0.2.0"


def release_source(tag: str) -> str:
    """Generated tags point one metadata commit past the tested source."""
    commit = git("rev-parse", f"{tag}^{{commit}}")
    if git("show", "-s", "--format=%s", commit) == f"Release {tag}":
        parent = git("rev-parse", f"{commit}^")
        if git("show", "-s", "--format=%b", commit) == f"Release-source: {parent}":
            return parent
    return commit


def calculate_base(stable: str | None, executable: str) -> str:
    """Let GitVersion see the last stable version on its actual source in a private clone."""
    if not stable:
        return FIRST_STABLE
    tag = f"v{stable}"
    parent = release_source(tag)
    head = git("rev-parse", "HEAD")
    if (
        parent == head
        or subprocess.run(["git", "merge-base", "--is-ancestor", parent, head], cwd=ROOT).returncode
    ):
        raise ValueError("Use a new commit based on the latest stable release")
    # The published tag includes HACS metadata and is not an ancestor of main.
    # Only the disposable clone gets a source anchor. No release ref is moved.
    with TemporaryDirectory() as folder:
        subprocess.run(
            ["git", "clone", "-q", "--no-tags", "--no-checkout", str(ROOT), folder], check=True
        )
        subprocess.run(["git", "switch", "-q", "-C", "main", head], cwd=folder, check=True)
        subprocess.run(["git", "update-ref", f"refs/tags/{tag}", parent], cwd=folder, check=True)
        env = {k: v for k, v in os.environ.items() if not k.startswith("GITHUB_")}
        if Path(executable).is_file():
            executable = str(Path(executable).resolve())
        version = subprocess.check_output(
            [executable, "/config", "GitVersion.yml", "/showvariable", "SemVer", "/nofetch"],
            cwd=folder,
            env=env,
            text=True,
        ).strip()
    if "-" in package_version(version) or version_key(version) <= version_key(stable):
        raise ValueError("GitVersion must advance the stable release")
    return version


def proposal(channel: str, executable: str) -> tuple[str, str | None]:
    tags = git("tag", "--list", "v*").splitlines()
    stable = latest_version([tag for tag in tags if "-" not in tag])
    base = calculate_base(stable, executable)
    # Prereleases for a different base must not change the stable release sequence.
    latest = latest_version([tag for tag in tags if tag.startswith(f"v{base}-")])
    version = next_version(base, latest, channel)
    if f"v{version}" in tags:
        raise ValueError("Tag already exists")
    if latest and channel != "stable" and latest.split("-")[1].startswith(channel + "."):
        if release_source("v" + latest) == git("rev-parse", "HEAD"):
            raise ValueError("This commit has already been published on that channel")
    return version, stable


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--channel", choices=CHANNELS, default="stable")
    parser.add_argument("--gitversion", default="dotnet-gitversion")
    args = parser.parse_args()
    version, _ = proposal(args.channel, args.gitversion)
    print("v" + version)


if __name__ == "__main__":
    try:
        main()
    except FileNotFoundError as error:
        raise SystemExit("Install GitVersion.Tool 6.8.2 or specify --gitversion PATH") from error
    except ValueError as error:
        raise SystemExit(str(error)) from error
