"""Check packaging/configuration contracts and translation consistency."""

import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
COMPONENT = ROOT / "custom_components" / "unifi_connect_lighting"


class TestRepository(unittest.TestCase):
    def test_manifest(self):
        manifest = json.loads((COMPONENT / "manifest.json").read_text())
        self.assertEqual(manifest["domain"], COMPONENT.name)
        self.assertTrue(manifest["config_flow"])
        self.assertEqual(manifest["iot_class"], "local_polling")
        self.assertRegex(manifest["version"], r"^\d+\.\d+\.\d+(?:-alpha\.\d+)?$")
        self.assertEqual(
            manifest["documentation"], "https://github.com/erenken/ha-unifi-connect-lighting"
        )

    def test_hacs_and_english_translation(self):
        hacs = json.loads((ROOT / "hacs.json").read_text())
        self.assertEqual(hacs["name"], "UniFi Connect Lighting")
        self.assertEqual(
            json.loads((COMPONENT / "strings.json").read_text()),
            json.loads((COMPONENT / "translations" / "en.json").read_text()),
        )

    def test_no_light_controls_in_discovery_alpha(self):
        for platform in ["light", "switch", "button", "event", "device_trigger"]:
            self.assertFalse((COMPONENT / f"{platform}.py").exists())
