"""Exercise version calculation and release preparation without creating Git refs."""

import json
import unittest
from datetime import date
from unittest.mock import patch

from scripts import versioning
from scripts.versioning import checked_tag, latest_version, next_version, prepare

TODAY = date(2026, 12, 19)
MANIFEST = '{"domain":"test","version": "0.1.0-alpha.1"}\n'
LOG = "# Changelog\n\n## Unreleased\n\n- Lighting\n"


class TestVersioning(unittest.TestCase):
    def test_first_stable_and_manual_channels(self):
        with (
            patch.object(
                versioning,
                "git",
                side_effect=lambda *args: "v0.2.0-alpha.3" if args[0] == "tag" else "new",
            ),
            patch.object(versioning, "release_source", return_value="old"),
        ):
            for channel, expected in (
                ("stable", "0.2.0"),
                ("alpha", "0.2.0-alpha.4"),
                ("beta", "0.2.0-beta.1"),
                ("rc", "0.2.0-rc.1"),
            ):
                self.assertEqual(versioning.proposal(channel, "unused"), (expected, None))

    def test_duplicate_prerelease(self):
        with (
            patch.object(versioning, "git", side_effect=["v0.2.0-alpha.3", "same"]),
            patch.object(versioning, "release_source", return_value="same"),
        ):
            with self.assertRaisesRegex(ValueError, "already been published"):
                versioning.proposal("alpha", "unused")

    def test_stable_ignores_unmerged_future_prerelease(self):
        with (
            patch.object(versioning, "git", return_value="v0.2.0\nv0.3.0-beta.1"),
            patch.object(versioning, "calculate_base", return_value="0.2.1") as base,
        ):
            self.assertEqual(versioning.proposal("stable", "tool"), ("0.2.1", "0.2.0"))
            base.assert_called_once_with("0.2.0", "tool")

    def test_metadata_parent(self):
        with patch.object(
            versioning,
            "git",
            side_effect=["tagged", "Release v0.2.0", "source", "Release-source: source"],
        ):
            self.assertEqual(versioning.release_source("v0.2.0"), "source")
        with patch.object(versioning, "git", side_effect=["tagged", "Original PR"]):
            self.assertEqual(versioning.release_source("v0.2.0-alpha.3"), "tagged")

    def test_order(self):
        tags = [
            "v0.1.0-alpha.9",
            "v0.1.0-alpha.10",
            "v0.1.0-beta.1",
            "v0.1.0-rc.1",
            "v0.1.0",
            "v0.2.0-alpha.1",
            "v0.10.0-alpha.1",
        ]
        for i, tag in enumerate(tags):
            self.assertEqual(
                latest_version(list(reversed(tags[: i + 1])) + ["vbad", "9.9.9"]), tag[1:]
            )

    def test_increment_and_promote(self):
        self.assertEqual(next_version("0.1.0", "0.1.0-alpha.1"), "0.1.0")
        self.assertEqual(next_version("0.1.0", "0.1.0-alpha.9", "alpha"), "0.1.0-alpha.10")
        self.assertEqual(next_version("0.1.0", "0.1.0-alpha.2", "beta"), "0.1.0-beta.1")
        self.assertEqual(next_version("0.1.0", "0.1.0-beta.2", "rc"), "0.1.0-rc.1")
        self.assertEqual(next_version("0.2.0", "0.1.0", "alpha"), "0.2.0-alpha.1")

    def test_update_preserves_history(self):
        history = "## 0.1.0-alpha.1 — 2026-12-18\n\n- Initial\n"
        version, manifest, log = prepare(MANIFEST, LOG + history, "0.1.0", TODAY)
        self.assertEqual(json.loads(manifest)["version"], "0.1.0")
        self.assertIn("## 0.1.0 — 2026-12-19", log)
        self.assertTrue(log.endswith(history))
        self.assertEqual(checked_tag(version, log, "0.1.0-alpha.1"), "v0.1.0")
        with self.assertRaises(ValueError):
            checked_tag(version, log, version)

    def test_reject_rollback_and_invalid_notes(self):
        with self.assertRaises(ValueError):
            next_version("0.1.0", "0.1.0-rc.2", channel="beta")
        with self.assertRaises(ValueError):
            next_version("0.1.0", "0.2.0")
        for log in ("", "## Unreleased\n", LOG * 2, "## 2.0.0 — Unreleased\n- Wrong"):
            with self.assertRaises(ValueError):
                prepare(MANIFEST, log, "0.1.0", TODAY)
