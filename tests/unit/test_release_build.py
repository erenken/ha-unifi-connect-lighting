"""Check the branch policy and generated package for HACS."""

import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zipfile import ZipFile

from scripts import build, release_build
from scripts.release_build import changes, validate_target, verify


class TestReleaseBuild(unittest.TestCase):
    def test_release_policy(self):
        validate_target("push", "refs/heads/main", "stable")
        for channel in ("alpha", "beta", "rc"):
            validate_target("workflow_dispatch", "refs/heads/work/test", channel)
        for event, ref, channel in (
            ("pull_request", "refs/heads/main", "stable"),
            ("workflow_dispatch", "refs/heads/main", "stable"),
            ("workflow_dispatch", "refs/heads/main", "alpha"),
            ("push", "refs/heads/main", "rc"),
            ("push", "refs/heads/work/test", "alpha"),
            ("workflow_dispatch", "refs/heads/work/test", "stable"),
            ("workflow_dispatch", "refs/tags/work/test", "alpha"),
        ):
            with self.subTest(ref=ref, channel=channel), self.assertRaises(ValueError):
                validate_target(event, ref, channel)

    def test_only_new_changelog_entries(self):
        old = "## Unreleased\n- Old\n\n## Past\n- Older"
        new = old.replace("- Old", "- New\n- Old")
        self.assertEqual(changes(new, old, "Title"), "- New")
        self.assertEqual(changes(old, old, "Title"), "- Title")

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
                path = build.build(output, tag="v0.2.0")
                self.assertEqual(verify(output, "0.2.0", log), path)
                with self.assertRaises(ValueError):
                    verify(output, "0.2.1", log)
                with ZipFile(path, "a") as archive:
                    archive.writestr("extra.py", "unexpected")
                with self.assertRaises(ValueError):
                    verify(output, "0.2.0", log)
