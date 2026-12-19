"""Test the decision to reuse validation without downloading any PR files."""

import subprocess
import unittest
from unittest.mock import patch

from scripts import pr_validation


class TestPrValidation(unittest.TestCase):
    @patch("scripts.pr_validation.api")
    @patch("subprocess.check_output", return_value="tree base head\n")
    def test_exact_successful_merge(self, git, api):
        run = dict(event="pull_request", head_sha="head", conclusion="success", id=42)
        artifact = dict(name="pr-verified-tree", expired=False)
        for run_changes, artifact_changes, expected in [
            ({}, {}, 42),
            ({"event": "push"}, {}, None),
            ({"head_sha": "other"}, {}, None),
            ({"conclusion": "failure"}, {}, None),
            ({}, {"expired": True}, None),
            ({}, {"name": "pr-verified-another-tree"}, None),
            ({}, {"name": "unifi-connect-lighting-preview"}, None),
        ]:
            with self.subTest(run=run_changes, artifact=artifact_changes):
                api.side_effect = [
                    {"workflow_runs": [run | run_changes]},
                    {"artifacts": [artifact | artifact_changes]},
                ]
                self.assertEqual(pr_validation.find_validation(), expected)

    @patch("scripts.pr_validation.api")
    @patch("subprocess.check_output")
    def test_fallback(self, git, api):
        for git.return_value in ("tree parent", "tree", "tree base head another"):
            self.assertIsNone(pr_validation.find_validation())
        api.assert_not_called()
        git.return_value = "tree base head"
        api.side_effect = [
            {"workflow_runs": []},
            {},
            subprocess.TimeoutExpired("gh", 20),
            FileNotFoundError(),
        ]
        for _ in range(4):
            self.assertIsNone(pr_validation.find_validation())
