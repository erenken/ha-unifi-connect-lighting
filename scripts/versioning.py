"""Preview a release, prepare its PR, or validate a reviewed release on main."""

import argparse
import json
import os
import re
import shutil
import subprocess
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts.build import COMPONENT, ROOT, VERSION, build, package_version, release_notes
from scripts.release_build import download, verify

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
    return subprocess.check_output(["git", *args], cwd=ROOT, text=True).strip()


def github_cli() -> str:
    """Also support VS Code sessions started before the Windows CLI installer ran."""
    executable = shutil.which("gh")
    if executable:
        return executable
    if os.name == "nt":
        installed = Path(os.environ["ProgramFiles"]) / "GitHub CLI" / "gh.exe"
        if installed.is_file():
            return str(installed)
    raise ValueError("Install GitHub CLI and run gh auth login to read the main build")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--apply", action="store_true", help="Update files on the current work branch"
    )
    mode.add_argument(
        "--pr", action="store_true", help="Create a work branch and open a release PR"
    )
    mode.add_argument(
        "--check", action="store_true", help="Print the validated tag for publication"
    )
    mode.add_argument(
        "--resolve", action="store_true", help="Resolve the tested main artifact in Actions"
    )
    parser.add_argument("--channel", choices=CHANNELS)
    args = parser.parse_args()
    if (args.check or args.resolve) and args.channel:
        parser.error("Publication uses the reviewed channel")
    if args.pr:
        if git("status", "--porcelain"):
            parser.error("--pr requires a clean checkout")
        git("fetch", "origin", "main", "--tags")
        if git("rev-parse", "HEAD") != git("rev-parse", "origin/main"):
            parser.error("Start --pr from the latest origin/main commit")
    if args.apply and not git("branch", "--show-current").startswith("work/"):
        parser.error("--apply requires a work/* branch")

    latest = latest_version(git("tag", "--list", "v*").splitlines())
    manifest = MANIFEST.read_text(encoding="utf-8")
    current = json.loads(manifest)["version"]
    log = CHANGELOG.read_text(encoding="utf-8")
    if args.check or args.resolve:
        tag = checked_tag(current, log, latest)
        if args.resolve:
            output = ROOT / "dist"
            run = download(github_cli(), git("rev-parse", "HEAD"), output)
            verify(output, current, log)
            with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as stream:
                print(f"run={run}", file=stream)
                print(f"tag={tag}", file=stream)
        print(tag)
        return

    gh = github_cli()
    with TemporaryDirectory() as folder:
        download(gh, git("rev-parse", "origin/main"), Path(folder))
        base = (Path(folder) / "gitversion.txt").read_text(encoding="utf-8").strip()
    version = next_version(base, latest, args.channel or "stable")
    tag = "v" + version
    print(f"Latest local tag: {'v' + latest if latest else 'none'} | Proposed: {tag}")
    if not (args.apply or args.pr):
        return
    _, manifest, log = prepare(manifest, log, version, date.today())
    branch = f"work/release-{tag}"
    if args.pr:
        git("switch", "-c", branch)
    MANIFEST.write_text(manifest, encoding="utf-8")
    CHANGELOG.write_text(log, encoding="utf-8")
    print(build(ROOT / "dist", tag=tag))
    if args.pr:
        title = f"Prepare {tag}"
        git("add", "--", str(MANIFEST), str(CHANGELOG))
        git("commit", "-m", title)
        git("push", "--no-follow-tags", "-u", "origin", branch)
        subprocess.run(
            [
                gh,
                "pr",
                "create",
                "--base",
                "main",
                "--head",
                branch,
                "--title",
                title,
                "--body-file",
                "dist/notes.md",
            ],
            cwd=ROOT,
            check=True,
        )


if __name__ == "__main__":
    try:
        main()
    except (ValueError, FileNotFoundError) as error:
        raise SystemExit(str(error)) from error
