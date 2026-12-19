"""Synthetic fixtures only; production Connect responses still need confirmation."""

import json
import unittest

from custom_components.unifi_connect_lighting.models import (
    diagnostic_summary,
    dimmers,
    model_of,
    panels,
)


class TestDiscovery(unittest.TestCase):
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
        self.assertFalse(data["controls_enabled"])
        self.assertEqual(data["device_shapes"][0]["fields"]["shadow"]["brightness"], 42)
        self.assertNotIn("private", json.dumps(data).lower())
        self.assertNotIn("password", json.dumps(data).lower())
        self.assertNotIn("token", json.dumps(data).lower())

    def test_empty_and_unknown(self):
        self.assertEqual(diagnostic_summary([])["total_devices"], 0)
        self.assertEqual(diagnostic_summary([self.display])["candidate_panels"], 0)
        self.assertEqual(len(diagnostic_summary([self.display])["device_shapes"]), 1)
