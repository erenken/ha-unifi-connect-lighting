"""Offline tests for release policy and installable ZIPs."""

import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from scripts.build import COMPONENT, build, package_version, release_notes


class TestBuild(unittest.TestCase):
    def test_channels(self):
        for suffix in ("-alpha.1", "-beta.10", "-rc.2", ""):
            version = "1.2.3" + suffix
            self.assertEqual(package_version(version), version)
            self.assertEqual(package_version(version, 42), "1.2.3-alpha.42")
            log = f"## {version} — 2026-12-19\n\n- Changes\n## Older\n- Previous"
            self.assertEqual(release_notes(version, "v" + version, log), "- Changes\n")

    def test_invalid_versions(self):
        for version in ("01.0.0", "v1.0.0", "1.0", "1.0.0-rc.01", "1.0.0-dev.1", "1.0.0+git"):
            with self.subTest(version=version), self.assertRaises(ValueError):
                package_version(version)
        with self.assertRaises(ValueError):
            package_version("1.0.0", 0)

    def test_release_guard(self):
        log = "## 1.0.0 — 2026-12-19\n- Changes\n"
        for tag, entry in (
            ("1.0.0", log),
            ("v1.0.1", log),
            ("v1.0.0", log * 2),
            ("v1.0.0", "## Newer\n" + log),
            ("v1.0.0", log.replace("2026-12-19", "Unreleased")),
            ("v1.0.0", log.splitlines()[0]),
            ("v1.0.0", ""),
        ):
            with self.subTest(tag=tag, entry=entry), self.assertRaises(ValueError):
                release_notes("1.0.0", tag, entry)

    def test_zip(self):
        prefix = f"custom_components/{COMPONENT.name}/"
        source = COMPONENT / "manifest.json"
        original = source.read_bytes()
        version = json.loads(original)["version"]
        with TemporaryDirectory() as folder:
            for preview in (None, 42):
                expected = package_version(version, preview)
                path = build(Path(folder), preview)
                self.assertEqual(path.name, f"{COMPONENT.name}-{expected}.zip")
                self.assertEqual(path.read_bytes(), build(Path(folder), preview).read_bytes())
                with ZipFile(path) as archive:
                    names = archive.namelist()
                    self.assertTrue(
                        all(n.startswith(prefix) and "__pycache__" not in n for n in names)
                    )
                    for name in (
                        "__init__.py",
                        "binary_sensor.py",
                        "button.py",
                        "select.py",
                        "presets.py",
                        "websocket.py",
                        "translations/en.json",
                        "brand/icon.png",
                        "brand/icon@2x.png",
                    ):
                        self.assertIn(prefix + name, names)
                    self.assertEqual(
                        json.loads(archive.read(prefix + "manifest.json"))["version"], expected
                    )
                self.assertEqual(source.read_bytes(), original)
            with self.assertRaises(ValueError):
                build(Path(folder), 42, "v" + version)
