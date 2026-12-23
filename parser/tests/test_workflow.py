"""Guard the permission and event boundaries of the firmware workflow."""

from pathlib import Path

import yaml

from tasmota_catalog.profile import REGISTRY


def test_build_requires_owner_merge() -> None:
    """Keep issue processing separate from builds and never publish on PR close."""
    path = Path(__file__).resolve().parents[2] / ".github/workflows/firmware-profile.yml"
    workflow = yaml.load(path.read_text(), Loader=yaml.BaseLoader)
    events = workflow["on"]
    assert set(events) == {"issues", "pull_request"}
    assert events["pull_request"] == {"types": ["closed"], "branches": ["main"]}
    jobs = workflow["jobs"]
    prepare, build = jobs["prepare"], jobs["build"]
    assert "issue.user.login == github.repository_owner" in prepare["if"]
    assert "github.event.sender.login == github.repository_owner" in prepare["if"]
    assert "pull_request.merged == true" in build["if"]
    assert "pull_request.merged_by.login == github.repository_owner" in build["if"]
    assert "pull_request.head.repo.full_name == github.repository" in build["if"]
    assert "write" not in build["permissions"].values()
    assert "issue.body" not in path.read_text()
    assert "pio run" not in str(prepare)
    assert build["steps"][-1] == {"uses": "./.github/actions/compile"}
    for job in jobs.values():
        assert int(job["timeout-minutes"]) > 0
        for step in job["steps"]:
            if "uses" in step and not step["uses"].startswith("./"):
                assert len(step["uses"].split("@")[1]) == 40


def test_manual_and_merged_builds_share_compiler() -> None:
    """Both inputs must produce the same checked artifact format."""
    github = Path(__file__).resolve().parents[2] / ".github"
    build = yaml.load((github / "workflows/build.yml").read_text(), Loader=yaml.BaseLoader)
    triggers = build["on"]["workflow_dispatch"]["inputs"]
    assert set(triggers["preset"]["options"]) == set(REGISTRY["presets"]) | {"custom"}
    job = build["jobs"]["build"]
    save = build["jobs"]["save"]
    assert "github.ref == 'refs/heads/main'" in save["if"]
    assert "github.actor == github.repository_owner" in save["if"]
    assert save["permissions"] == {"contents": "write"}
    assert "write" not in build["permissions"].values()
    assert "needs.save.outputs.commit" in job["steps"][0]["with"]["ref"]
    assert "needs.save.result == 'success'" in job["if"]
    assert "github.actor == github.repository_owner" in job["if"]
    assert job["steps"][-1] == {"uses": "./.github/actions/compile"}
    action = (github / "actions/compile/action.yml").read_text()
    assert "pio run" in action and "tasmota32.factory.bin" in action and "SHA256SUMS" in action
    for step in yaml.safe_load(action)["runs"]["steps"]:
        if "uses" in step:
            assert len(step["uses"].split("@")[1]) == 40
        else:
            assert step["shell"] == "bash"
