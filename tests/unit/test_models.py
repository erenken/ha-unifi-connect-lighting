"""Synthetic fixtures based on Connect inventory schemas."""

import json
import unittest
from pathlib import Path

from custom_components.unifi_connect_lighting.api import extract_devices
from custom_components.unifi_connect_lighting.models import (
    diagnostic_summary,
    dimmers,
    lighting_groups,
    model_of,
    panels,
)


class TestDiscovery(unittest.TestCase):
    def test_connect_3_24_33_inventory(self):
        fixture = Path(__file__).parents[1] / "fixtures" / "connect_inventory.json"
        devices = extract_devices(json.loads(fixture.read_text(encoding="utf-8")))
        self.assertEqual([model_of(d) for d in devices], ["ULED-AC", "UDIM-AC", None])
        summary = diagnostic_summary(devices)
        self.assertEqual(summary["candidate_panels"], 1)
        self.assertEqual(summary["candidate_dimmers"], 1)
        self.assertNotIn("panel-1", json.dumps(summary))

    def test_direct_membership_by_id(self):
        fixture = Path(__file__).parents[1] / "fixtures" / "connect_inventory.json"
        devices = json.loads(fixture.read_text(encoding="utf-8"))["data"]
        panel = devices[0]
        self.assertFalse(lighting_groups(devices[1:]))
        group = panel["groups"][0]
        panel["groups"].extend([None, {}, group, dict(group, id="group-2"), dict(group, id="")])
        devices.extend([dict(panel, id="bad", groups=None), dict(panel, id="unknown", type={})])
        groups = lighting_groups(devices)
        self.assertEqual(set(groups), {"group-1", "group-2"})
        for item in groups.values():
            self.assertEqual(item.name, "Test room")
            self.assertEqual(list(item.panels), ["panel-1"])

    def setUp(self):
        self.panel = {
            "id": "private-id",
            "name": "Private living room",
            "type": {"platform": "ULED-AC"},
            "shadow": {
                "brightness": 42,
                "power": True,
                "password": "private-password",
                "macAddress": "private-mac",
                "name": "private-name",
                "nested": {"token": "private-token", "value": 3},
            },
        }
        self.dimmer = {"type": {"platform": "UDIM-AC"}}
        self.display = {"type": {"platform": "UC-Display-SE-21"}, "name": "ULED-AC"}
        self.devices = [self.panel, self.dimmer, self.display, {"type": None}]

    def test_exact_matching(self):
        self.assertEqual(panels(self.devices), [self.panel])
        self.assertEqual(dimmers(self.devices), [self.dimmer])
        self.assertIsNone(model_of(self.display))
        self.assertIsNone(model_of({"model": "ULED-AC-like"}))
        self.assertEqual(model_of({"modelKey": " uled-ac "}), "ULED-AC")
        self.assertEqual(model_of({"type": "UDIM-AT"}), "UDIM-AT")

    def test_redaction_and_counts(self):
        data = diagnostic_summary(self.devices)
        self.assertEqual(data["candidate_panels"], 1)
        self.assertEqual(data["candidate_dimmers"], 1)
        self.assertIsNone(data["automations_discovered"])
        self.assertEqual(data["device_shapes"][0]["fields"]["shadow"]["brightness"], 42)
        self.assertNotIn("private", json.dumps(data).lower())
        self.assertNotIn("password", json.dumps(data).lower())
        self.assertNotIn("token", json.dumps(data).lower())

    def test_empty_and_unknown(self):
        self.assertEqual(diagnostic_summary([])["total_devices"], 0)
        self.assertEqual(diagnostic_summary([self.display])["candidate_panels"], 0)
        self.assertEqual(len(diagnostic_summary([self.display])["device_shapes"]), 1)
