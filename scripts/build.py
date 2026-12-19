"""Build deterministic manual installs and validate reviewed GitHub releases."""

import argparse
import json
import re
from datetime import date
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
COMPONENT = ROOT / "custom_components" / "unifi_connect_lighting"
NUMBER = r"(?:0|[1-9][0-9]*)"
VERSION = re.compile(rf"{NUMBER}\.{NUMBER}\.{NUMBER}(?:-(?:alpha|beta|rc)\.{NUMBER})?")


def package_version(version: str, preview: int | None = None) -> str:
    if not VERSION.fullmatch(version):
        raise ValueError(f"Unsupported manifest version: {version}")
    if preview is None:
        return version
    if preview < 1:
        raise ValueError("Preview number must be positive")
    return f"{version.split('-')[0]}-alpha.{preview}"


def release_notes(version: str, tag: str, changelog: str) -> str:
    """Require a single dated entry for the exact release at the top."""
    if tag != f"v{package_version(version)}":
        raise ValueError("Tag must equal v followed by the manifest version")
    sections = re.split(r"^## ", changelog, flags=re.MULTILINE)[1:]
    matches = [s for s in sections if s.startswith(f"{version} — ")]
    if len(matches) != 1 or matches[0] != sections[0]:
        raise ValueError("Expected one matching version at the top of CHANGELOG.md")
    heading, _, notes = matches[0].partition("\n")
    date.fromisoformat(heading.split(" — ")[1])
    if not notes.strip():
        raise ValueError("Release notes cannot be empty")
    return notes.strip() + "\n"


def component_files() -> list[Path]:
    return [
        *COMPONENT.glob("*.py"),
        COMPONENT / "manifest.json",
        COMPONENT / "strings.json",
        *COMPONENT.glob("translations/*.json"),
        COMPONENT / "brand/icon.png",
        COMPONENT / "brand/icon@2x.png",
    ]


def build(
    output: Path,
    preview: int | None = None,
    tag: str | None = None,
    *,
    calculated: str | None = None,
) -> Path:
    manifest = json.loads((COMPONENT / "manifest.json").read_text(encoding="utf-8"))
    if manifest["domain"] != COMPONENT.name:
        raise ValueError("Manifest domain must match component folder")
    version = package_version(manifest["version"], preview)
    if calculated is not None:
        if preview is not None or tag is not None:
            raise ValueError("Cannot combine a calculated preview with another version")
        version = package_version(calculated)
    output.mkdir(exist_ok=True, parents=True)
    if tag is not None:
        if preview is not None:
            raise ValueError("Cannot release a preview override")
        notes = release_notes(version, tag, (ROOT / "CHANGELOG.md").read_text(encoding="utf-8"))
        (output / "notes.md").write_text(notes, encoding="utf-8")
    target = output / f"{COMPONENT.name}-{version}.zip"
    files = component_files()
    with ZipFile(target, "w") as archive:
        for path in sorted(files, key=lambda p: p.as_posix()):
            data = path.read_bytes()
            if version != manifest["version"] and path.name == "manifest.json":
                data = (json.dumps(dict(manifest, version=version), indent=2) + "\n").encode()
            info = ZipInfo(path.relative_to(ROOT).as_posix())
            info.compress_type = ZIP_DEFLATED
            archive.writestr(info, data)
    with ZipFile(target) as archive:
        packaged = json.loads(archive.read(f"custom_components/{COMPONENT.name}/manifest.json"))
        if archive.testzip() is not None or packaged["version"] != version:
            raise ValueError("Invalid generated ZIP")
    return target


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--preview", type=int, help="CI alpha build number")
    mode.add_argument("--release-tag", help="Validate tag and extract dated changelog notes")
    parser.add_argument("--alpha-base", help="Calculated numeric base for a work preview")
    args = parser.parse_args()
    if args.alpha_base is not None:
        if args.preview is None or "-" in args.alpha_base:
            parser.error("--alpha-base requires a numeric base and --preview")
        print(build(ROOT / "dist", calculated=package_version(args.alpha_base, args.preview)))
    else:
        print(build(ROOT / "dist", args.preview, args.release_tag))
