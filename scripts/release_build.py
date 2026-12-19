"""Package GitVersion builds and locate successful main push artifacts."""

import argparse
import json
import subprocess
from pathlib import Path
from zipfile import ZipFile

from scripts.build import COMPONENT, ROOT, build, component_files, package_version, release_notes

ARTIFACT = "unifi-connect-lighting-main"


def candidate(base: str, manifest: str, log: str) -> str:
    """Allow an explicitly reviewed prerelease on the calculated main base."""
    if "-" in package_version(base):
        raise ValueError("Expected a stable GitVersion base on main")
    heading = next((line for line in log.splitlines() if line.startswith("## ")), "")
    if package_version(manifest).startswith(base + "-") and heading.startswith(f"## {manifest} — "):
        return manifest
    return base


def package(output: Path, version: str, branch: str) -> Path:
    version = package_version(version)
    if branch.startswith("work/") and "-alpha." in version:
        return build(output, calculated=version)
    if branch != "main":
        raise ValueError("Expected main or a work/* alpha build")
    manifest = json.loads((COMPONENT / "manifest.json").read_text(encoding="utf-8"))
    log = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    target = candidate(version, manifest["version"], log)
    path = build(output, calculated=target)
    (output / "gitversion.txt").write_text(version, encoding="utf-8")
    if target == manifest["version"] and "## Unreleased" not in log:
        notes = release_notes(target, "v" + target, log)
        (output / "notes.md").write_text(notes, encoding="utf-8")
    return path


def download(gh: str, sha: str, output: Path) -> str:
    """Only accept a successful push build for the exact main commit."""
    endpoint = (
        "repos/{owner}/{repo}/actions/workflows/build-tests.yml/runs"
        f"?branch=main&event=push&head_sha={sha}&status=success&per_page=1"
    )
    runs = json.loads(subprocess.check_output([gh, "api", endpoint], cwd=ROOT))["workflow_runs"]
    if not runs or (
        runs[0]["head_sha"],
        runs[0]["head_branch"],
        runs[0]["event"],
        runs[0]["conclusion"],
    ) != (sha, "main", "push", "success"):
        raise ValueError("No successful Build and Test push for this main commit")
    run = str(int(runs[0]["id"]))
    try:
        subprocess.run(
            [gh, "run", "download", run, "-n", ARTIFACT, "-D", str(output)], cwd=ROOT, check=True
        )
    except subprocess.CalledProcessError as error:
        raise ValueError(
            f"Could not download {ARTIFACT} from run {run}. Check Actions access and "
            "ensure the main push ran the GitVersion workflow and its artifact has not expired."
        ) from error
    return run


def verify(output: Path, version: str, log: str) -> Path:
    base = (output / "gitversion.txt").read_text(encoding="utf-8").strip()
    if candidate(base, version, log) != version:
        raise ValueError("Prepare the GitVersion release through a reviewed PR first")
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
    parser.add_argument("branch")
    parser.add_argument("version")
    args = parser.parse_args()
    print(package(ROOT / "dist", args.version, args.branch))
