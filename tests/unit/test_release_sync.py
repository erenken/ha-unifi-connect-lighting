"""Stable release metadata and protected PR safeguards."""

import unittest
from unittest.mock import Mock, patch

from scripts import release_sync as sync
from scripts.release_build import changes

TAG = "v1.2.3"
BRANCH = sync.PREFIX + TAG
MANIFEST = '{"version": "1.2.3"}'
LOG = "# Changelog\n\n## 1.2.3 — 2026-12-19\n\n- Shipped"
ROLLED = LOG.replace("## 1.2.3", "## Unreleased\n\n## 1.2.3") + "\n"


class TestReleaseSync(unittest.TestCase):
    def setUp(self):
        self.responses = {
            ("tag", "--list", TAG): TAG,
            ("rev-parse", "HEAD^1"): "source",
            ("rev-parse", TAG + "^"): "source",
            ("show", f"{TAG}:{sync.MANIFEST_PATH}"): MANIFEST,
            ("show", f"{TAG}:CHANGELOG.md"): LOG,
            ("diff", "--name-only", "--no-renames", "source", "HEAD"): (
                "CHANGELOG.md\n" + sync.MANIFEST_PATH
            ),
            ("diff", "--summary", "source", "HEAD"): "",
        }
        self.enterContext(patch.object(sync, "git", side_effect=lambda *a: self.responses[a]))
        self.source = self.enterContext(patch.object(sync, "release_source", return_value="source"))
        self.manifest = Mock()
        self.manifest.read_text.return_value = MANIFEST + "\n"
        self.log = Mock()
        self.log.read_text.return_value = ROLLED
        self.enterContext(patch.multiple(sync, MANIFEST=self.manifest, CHANGELOG=self.log))

    def test_rollover_and_next_release(self):
        self.assertEqual(sync.metadata(TAG, "source"), (MANIFEST + "\n", ROLLED))
        self.assertTrue(sync.is_sync(BRANCH))
        next_log = ROLLED.replace("## Unreleased", "## Unreleased\n\n- Next")
        self.assertEqual(changes(next_log, "## Unreleased\n- Shipped", "Title"), "- Next")
        self.assertFalse(sync.is_sync("work/feature"))

    def test_prerelease_and_stale_source(self):
        with self.assertRaises(ValueError):
            sync.metadata(TAG + "-alpha.1", "source")
        self.source.return_value = "older"
        self.assertFalse(sync.is_sync(BRANCH))
        with self.assertRaises(ValueError):
            sync.metadata(TAG, "source")

    def test_mismatched_tag_manifest(self):
        self.responses["show", f"{TAG}:{sync.MANIFEST_PATH}"] = '{"version":"1.2.2"}'
        with self.assertRaises(ValueError):
            sync.metadata(TAG, "source")

    def test_branch_cannot_hide_other_changes(self):
        self.responses["diff", "--name-only", "--no-renames", "source", "HEAD"] += "\nREADME.md"
        self.assertFalse(sync.is_sync(BRANCH))

    def test_branch_cannot_hide_metadata_edits(self):
        self.log.read_text.return_value += "- Unrelated\n"
        self.assertFalse(sync.is_sync(BRANCH))
        self.log.read_text.return_value = ROLLED
        self.manifest.read_text.return_value = "{}"
        self.assertFalse(sync.is_sync(BRANCH))

    @patch.object(sync, "verified_run")
    @patch.object(sync, "api")
    def test_wait_requires_current_source_and_verified_tree(self, api, verified):
        api.return_value = {"object": {"sha": "other"}}
        with self.assertRaises(ValueError):
            sync.wait_for_validation("source", "head", "tree")
        verified.assert_not_called()
        api.return_value = {"object": {"sha": "source"}}
        verified.return_value = 123
        sync.wait_for_validation("source", "head", "tree")
        verified.assert_called_once_with("head", "tree")

    @patch.object(sync, "verified_run", return_value=None)
    @patch.object(sync, "api")
    def test_failed_checks_stop_merge(self, api, _verified):
        api.side_effect = [
            {"object": {"sha": "source"}},
            {"workflow_runs": [{"conclusion": "failure"}]},
        ]
        with self.assertRaisesRegex(ValueError, "checks failed"):
            sync.wait_for_validation("source", "head", "tree")
