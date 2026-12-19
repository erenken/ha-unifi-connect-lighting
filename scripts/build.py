"""Build a deterministic manual-install ZIP, containing only integration files."""

import json
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
COMPONENT = ROOT / "custom_components" / "unifi_connect_lighting"


def main():
    manifest = json.loads((COMPONENT / "manifest.json").read_text())
    if manifest["domain"] != COMPONENT.name:
        raise ValueError("Manifest domain must match component folder")
    target = ROOT / "dist" / f"{COMPONENT.name}-{manifest['version']}.zip"
    target.parent.mkdir(exist_ok=True)
    with ZipFile(target, "w") as archive:
        for path in sorted(COMPONENT.rglob("*")):
            if path.is_file() and path.suffix in (".py", ".json"):
                info = ZipInfo(path.relative_to(ROOT).as_posix())
                info.compress_type = ZIP_DEFLATED
                archive.writestr(info, path.read_bytes())
    with ZipFile(target) as archive:
        if archive.testzip() is not None:
            raise ValueError("Invalid generated ZIP")
    print(target)


if __name__ == "__main__":
    main()
