"""Find a successful PR build for the exact files merged into main."""

import json
import subprocess


def api(path: str) -> dict:
    return json.loads(
        subprocess.check_output(["gh", "api", "repos/{owner}/{repo}/" + path], timeout=20)
    )


def verified_run(head: str, tree: str) -> int | None:
    """The PR head identifies the run. The marker identifies its tested merge tree."""
    runs = api(
        "actions/workflows/build-tests.yml/runs"
        f"?event=pull_request&head_sha={head}&status=success&per_page=1"
    )["workflow_runs"]
    if not runs:
        return None
    run = runs[0]
    if (run["event"], run["head_sha"], run["conclusion"]) != ("pull_request", head, "success"):
        return None
    run_id = int(run["id"])
    artifacts = api(f"actions/runs/{run_id}/artifacts")["artifacts"]
    if any(
        item["name"] == f"pr-verified-{tree}" and item["expired"] is False for item in artifacts
    ):
        return run_id
    return None


def find_validation() -> int | None:
    """Fall back to testing main when a two-parent merge or proof is missing."""
    try:
        tree, *parents = subprocess.check_output(
            ["git", "show", "-s", "--format=%T %P", "HEAD"], text=True
        ).split()
        if len(parents) == 2:
            return verified_run(parents[1], tree)
    except (OSError, subprocess.SubprocessError, KeyError, TypeError, ValueError):
        pass
    return None


if __name__ == "__main__":
    print(find_validation() or "")
