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
    def test_release_outputs_pin_run_and_tag(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            manifest = root / "manifest.json"
            log = root / "CHANGELOG.md"
            outputs = root / "outputs"
            _, data, notes = prepare(MANIFEST, LOG, "0.1.0", TODAY)
            manifest.write_text(data, encoding="utf-8")
            log.write_text(notes, encoding="utf-8")
            with (
                patch.multiple(versioning, MANIFEST=manifest, CHANGELOG=log, ROOT=root),
                patch.object(versioning, "github_cli", return_value="gh"),
                patch.object(versioning, "git", side_effect=["v0.1.0-alpha.1", "abc"]),
                patch.object(versioning, "download", return_value="123") as download,
                patch.object(versioning, "verify") as verify,
                patch.dict("os.environ", GITHUB_OUTPUT=str(outputs)),
                patch("sys.argv", ["versioning", "--resolve"]),
                patch("sys.stdout"),
            ):
                versioning.main()
            download.assert_called_once_with("gh", "abc", root / "dist")
            verify.assert_called_once_with(root / "dist", "0.1.0", notes)
            self.assertEqual(
                outputs.read_text(encoding="utf-8").splitlines(), ["run=123", "tag=v0.1.0"]
            )

    def test_pr_mode_stops_at_review(self):
        def main_build(gh, sha, output):
            (output / "gitversion.txt").write_text("0.1.0", encoding="utf-8")

        with TemporaryDirectory() as folder:
            manifest = Path(folder) / "manifest.json"
            log = Path(folder) / "CHANGELOG.md"
            manifest.write_text(MANIFEST, encoding="utf-8")
            log.write_text(LOG, encoding="utf-8")
            with (
                patch.object(versioning, "MANIFEST", manifest),
                patch.object(versioning, "CHANGELOG", log),
                patch.object(versioning, "github_cli", return_value="gh"),
                patch.object(versioning, "download", side_effect=main_build),
                patch.object(versioning, "git", return_value="") as git,
                patch.object(versioning, "build") as build,
                patch("scripts.versioning.subprocess.run") as run,
                patch("sys.argv", ["versioning", "--pr"]),
                patch("builtins.print"),
            ):
                versioning.main()
            branch = "work/release-v0.1.0"
            self.assertIn(call("switch", "-c", branch), git.call_args_list)
            self.assertEqual(
                git.call_args, call("push", "--no-follow-tags", "-u", "origin", branch)
            )
            self.assertEqual(build.call_args.kwargs["tag"], "v0.1.0")
            self.assertEqual(
                run.call_args.args[0][:7],
                ["gh", "pr", "create", "--base", "main", "--head", branch],
            )
            self.assertEqual(run.call_count, 1)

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
