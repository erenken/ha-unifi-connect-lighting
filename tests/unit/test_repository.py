"""Check packaging/configuration contracts and translation consistency."""

import json
import unittest
from pathlib import Path
from struct import unpack

from scripts.build import package_version

ROOT = Path(__file__).resolve().parents[2]
COMPONENT = ROOT / "custom_components" / "unifi_connect_lighting"


class TestRepository(unittest.TestCase):
    def test_manifest(self):
        manifest = json.loads((COMPONENT / "manifest.json").read_text())
        self.assertEqual(manifest["domain"], COMPONENT.name)
        self.assertTrue(manifest["config_flow"])
        self.assertEqual(manifest["iot_class"], "local_polling")
        self.assertEqual(package_version(manifest["version"]), manifest["version"])
        for field in ("documentation", "issue_tracker", "codeowners", "name"):
            self.assertTrue(manifest[field])
        self.assertEqual(
            manifest["documentation"], "https://github.com/erenken/ha-unifi-connect-lighting"
        )

    def test_hacs_and_english_translation(self):
        hacs = json.loads((ROOT / "hacs.json").read_text())
        self.assertEqual(hacs["name"], "UniFi Connect Lighting")
        self.assertFalse(hacs.get("zip_release"))
        self.assertFalse(hacs.get("content_in_root"))
        self.assertEqual(
            [p for p in COMPONENT.parent.iterdir() if p.is_dir() and p.name != "__pycache__"],
            [COMPONENT],
        )
        self.assertEqual(
            json.loads((COMPONENT / "strings.json").read_text()),
            json.loads((COMPONENT / "translations" / "en.json").read_text()),
        )

    def test_brand_icons(self):
        for name, size in (("icon.png", 256), ("icon@2x.png", 512)):
            data = (COMPONENT / "brand" / name).read_bytes()
            self.assertEqual(data[:8], b"\x89PNG\r\n\x1a\n")
            self.assertEqual(unpack(">II", data[16:24]), (size, size))

    def test_no_unverified_control_platforms(self):
        for platform in ["switch", "button", "event", "device_trigger"]:
            self.assertFalse((COMPONENT / f"{platform}.py").exists())
