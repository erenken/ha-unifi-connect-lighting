"""Only exact, unambiguous light states qualify as preset matches."""

import json
import unittest
from copy import deepcopy
from pathlib import Path

from custom_components.unifi_connect_lighting.models import lighting_groups
from custom_components.unifi_connect_lighting.presets import (
    discover,
    matching_option,
    matching_preset,
    preset_options,
)


class TestPresets(unittest.TestCase):
    def setUp(self):
        fixtures = Path(__file__).parents[1] / "fixtures"
        devices = json.loads((fixtures / "connect_inventory.json").read_text(encoding="utf-8"))[
            "data"
        ]
        devices.append(dict(deepcopy(devices[0]), id="panel-2"))
        self.group = lighting_groups(devices)["group-1"]
        self.records = json.loads((fixtures / "automations.json").read_text(encoding="utf-8"))[
            "data"
        ]

    def test_unique_options(self):
        records = [
            dict(self.records[0], id=str(i), name=name)
            for i, name in enumerate(
                ["Reading", "Reading", "Custom", "Multiple matches", "Reading (2)"]
            )
        ]
        options = preset_options(discover(records))
        self.assertEqual(options, preset_options(discover(records[::-1])))
        self.assertEqual(len(options), 5)
        self.assertNotIn("Custom", options)
        self.assertNotIn("Multiple matches", options)
        self.assertEqual(options["Reading"], "0")

    def test_matching_option_uses_the_label_of_the_matching_id(self):
        duplicate = dict(self.records[2], id="first", name="Reading")
        presets = discover([self.records[0], duplicate])
        self.assertEqual(matching_option(self.group, presets), "Reading (2)")
        self.assertIsNone(matching_option(None, presets))
        self.assertIsNone(matching_option(self.group, {}))

    def test_ambiguous_or_unknown_state(self):
        self.records.append(dict(self.records[0], id="duplicate", name="Another schedule"))
        presets = list(discover(self.records).values())
        self.assertEqual(matching_preset(self.group, presets), "Multiple matches")
        self.group.panels["panel-2"]["online"] = False
        self.assertIsNone(matching_preset(self.group, presets))

    def test_mixed_targets_and_bad_actions(self):
        actions = self.records[0]["actions"]
        first, second = actions["devices"]
        for invalid in (
            {"devices": [first]},
            {"devices": [first, first, second]},
            {"devices": [first, second], "zones": ["another"]},
            {"devices": [first, dict(second, shadow={"o": True, "v": True})]},
            {"devices": [first, dict(second, shadow={"o": True, "other": 1})]},
            {"devices": [first, dict(second, relayShadow={"other": True})]},
            {"devices": [first, dict(second, delay=30)]},
            {"devices": [first, dict(second, options={"transition": 10})]},
            None,
        ):
            with self.subTest(actions=invalid):
                presets = discover([dict(self.records[0], actions=invalid)])
                self.assertEqual(matching_preset(self.group, list(presets.values())), "Custom")
