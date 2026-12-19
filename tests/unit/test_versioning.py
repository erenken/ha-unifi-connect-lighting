"""Exercise version calculation and release preparation without creating Git refs."""

import json
import unittest
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import call, patch

from scripts import versioning
from scripts.versioning import checked_tag, latest_version, next_version, prepare

TODAY = date(2026, 12, 19)
MANIFEST = '{"domain":"test","version": "0.1.0-alpha.1"}\n'
LOG = "# Changelog\n\n## Unreleased\n\n- Lighting\n"


class TestVersioning(unittest.TestCase):
    def test_pr_mode_stops_at_review(self):
        with TemporaryDirectory() as folder:
            manifest = Path(folder) / "manifest.json"
            log = Path(folder) / "CHANGELOG.md"
            manifest.write_text(MANIFEST, encoding="utf-8")
            log.write_text(LOG, encoding="utf-8")
            with (
                patch.object(versioning, "MANIFEST", manifest),
                patch.object(versioning, "CHANGELOG", log),
                patch.object(versioning, "github_cli", return_value="gh"),
                patch.object(versioning, "git", return_value="") as git,
                patch.object(versioning, "build") as build,
                patch("scripts.versioning.subprocess.run") as run,
                patch("sys.argv", ["versioning", "--pr"]),
                patch("builtins.print"),
            ):
                versioning.main()
            branch = "work/release-v0.1.0-alpha.1"
            self.assertIn(call("switch", "-c", branch), git.call_args_list)
            self.assertEqual(
                git.call_args, call("push", "--no-follow-tags", "-u", "origin", branch)
            )
            self.assertEqual(build.call_args.kwargs["tag"], "v0.1.0-alpha.1")
            self.assertEqual(
                run.call_args.args[0][:7],
                ["gh", "pr", "create", "--base", "main", "--head", branch],
            )
            self.assertEqual(run.call_count, 2)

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

    def test_first_release_and_staged_target(self):
        version, manifest, log = prepare(MANIFEST, LOG, None, TODAY)
        self.assertEqual(version, "0.1.0-alpha.1")
        self.assertEqual(manifest, MANIFEST)
        self.assertIn("## 0.1.0-alpha.1 — 2026-12-19", log)
        self.assertEqual(checked_tag(version, log, None), "v0.1.0-alpha.1")
        self.assertEqual(next_version("0.2.0-alpha.1", version), "0.2.0-alpha.1")
        with self.assertRaises(ValueError):
            prepare(manifest, log, None, TODAY)
        with self.assertRaises(ValueError):
            checked_tag(version, log, version)

    def test_increment_and_promote(self):
        for current, bump, channel, expected in [
            ("0.1.0-alpha.9", None, None, "0.1.0-alpha.10"),
            ("0.1.0-alpha.2", None, "beta", "0.1.0-beta.1"),
            ("0.1.0-beta.1", None, None, "0.1.0-beta.2"),
            ("0.1.0-beta.2", None, "rc", "0.1.0-rc.1"),
            ("0.1.0-rc.1", None, None, "0.1.0-rc.2"),
            ("0.1.0-rc.2", None, "stable", "0.1.0"),
            ("0.1.0", None, None, "0.1.1-alpha.1"),
            ("0.1.0", "patch", "stable", "0.1.1"),
            ("0.1.3", "minor", None, "0.2.0-alpha.1"),
            ("0.1.3", "major", "beta", "1.0.0-beta.1"),
        ]:
            with self.subTest(current=current, bump=bump, channel=channel):
                self.assertEqual(next_version(current, current, bump, channel), expected)

    def test_update_preserves_history(self):
        history = "## 0.1.0-alpha.1 — 2026-12-18\n\n- Initial\n"
        version, manifest, log = prepare(MANIFEST, LOG + history, "0.1.0-alpha.1", TODAY)
        self.assertEqual(json.loads(manifest)["version"], "0.1.0-alpha.2")
        self.assertTrue(log.endswith(history))
        self.assertEqual(checked_tag(version, log, "0.1.0-alpha.1"), "v0.1.0-alpha.2")

    def test_reject_rollback_and_invalid_notes(self):
        with self.assertRaises(ValueError):
            next_version("0.1.0-rc.2", "0.1.0-rc.2", channel="beta")
        with self.assertRaises(ValueError):
            next_version("0.1.0", "0.2.0")
        for log in ("", "## Unreleased\n", LOG * 2, "## 2.0.0 — Unreleased\n- Wrong"):
            with self.assertRaises(ValueError):
                prepare(MANIFEST, log, None, TODAY)
