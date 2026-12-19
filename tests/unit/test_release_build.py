"""Check the handoff from a main push to an approved release."""

import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zipfile import ZipFile

from scripts import build, release_build
from scripts.release_build import candidate, download, package, verify


class TestReleaseBuild(unittest.TestCase):
    def test_only_successful_main_push(self):
        valid = dict(id=42, head_sha="abc", head_branch="main", event="push", conclusion="success")
        with patch("subprocess.check_output") as api, patch("subprocess.run") as run:
            for change in (
                dict(head_sha="other"),
                dict(head_branch="work/test"),
                dict(event="pull_request"),
                dict(conclusion="failure"),
                None,
            ):
                api.return_value = json.dumps({"workflow_runs": [valid | change] if change else []})
                with self.assertRaises(ValueError):
                    download("gh", "abc", Path("dist"))
            run.assert_not_called()
            api.return_value = json.dumps({"workflow_runs": [valid]})
            self.assertEqual(download("gh", "abc", Path("dist")), "42")
            self.assertIn("unifi-connect-lighting-main", run.call_args.args[0])

    def test_channel_selection(self):
        version = "0.2.0-beta.2"
        log = f"## {version} — 2026-12-19\n- Test"
        self.assertEqual(candidate("0.2.0", version, log), version)
        self.assertEqual(candidate("0.2.1", version, log), "0.2.1")
        self.assertEqual(candidate("0.2.0", version, "## Unreleased\n" + log), "0.2.0")
        with self.assertRaises(ValueError):
            candidate(version, version, log)

    def test_verified_package(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            component = root / "custom_components" / build.COMPONENT.name
            component.mkdir(parents=True)
            (component / "brand").mkdir()
            for name in ("brand/icon.png", "brand/icon@2x.png", "strings.json", "light.py"):
                (component / name).write_bytes(b"fixture")
            (component / "manifest.json").write_text(
                json.dumps({"domain": component.name, "version": "0.2.0"}), encoding="utf-8"
            )
            log = "## 0.2.0 — 2026-12-19\n- Test\n"
            (root / "CHANGELOG.md").write_text(log, encoding="utf-8")
            output = root / "dist"
            with (
                patch.multiple(build, ROOT=root, COMPONENT=component),
                patch.multiple(release_build, ROOT=root, COMPONENT=component),
            ):
                with self.assertRaises(ValueError):
                    package(output, "0.2.0", "work/example")
                preview = package(output, "0.2.0-alpha.3", "work/example")
                self.assertIn("alpha.3", preview.name)
                path = package(output, "0.2.0", "main")
                self.assertEqual(verify(output, "0.2.0", log), path)
                with self.assertRaises(ValueError):
                    verify(output, "0.2.1", log)
                with ZipFile(path, "a") as archive:
                    archive.writestr("extra.py", "unexpected")
                with self.assertRaises(ValueError):
                    verify(output, "0.2.0", log)
