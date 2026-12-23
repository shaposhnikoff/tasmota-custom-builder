"""Enforce owner-only firmware generation without PR or review triggers."""

from pathlib import Path

import pytest
import yaml

from tasmota_catalog.profile import REGISTRY

ROOT = Path(__file__).resolve().parents[2]


def workflow(name: str) -> dict:
    """Preserve the workflow's on key."""
    return yaml.load((ROOT / f".github/workflows/{name}.yml").read_text(), Loader=yaml.BaseLoader)


@pytest.mark.parametrize(
    ("name", "event"), [("build", "workflow_dispatch"), ("firmware-profile", "issues")]
)
def test_owner_only(name: str, event: str) -> None:
    """Restrict first runs and re-runs. No job may create pull requests."""
    config = workflow(name)
    assert set(config["on"]) == {event}
    assert "pull-requests" not in str(config)
    assert "gh pr " not in str(config)
    assert "write" not in config["permissions"].values()
    for job in config["jobs"].values():
        assert "github.actor == github.repository_owner" in job["if"]
        assert "github.triggering_actor == github.repository_owner" in job["if"]
        assert int(job["timeout-minutes"]) > 0
        for step in job["steps"]:
            if "uses" in step and not step["uses"].startswith("./"):
                assert len(step["uses"].split("@")[1]) == 40
    build = config["jobs"]["build"]
    assert build["steps"][-1]["uses"] == "./.github/actions/compile"
    if event == "issues":
        assert config["on"]["issues"]["types"] == ["opened"]
        assert "github.event.issue.user.login == github.repository_owner" in build["if"]
        assert "github.event.sender.login == github.repository_owner" in build["if"]
        assert "issue.body" not in str(config)
    else:
        inputs = config["on"][event]["inputs"]
        assert set(inputs["preset"]["options"]) == set(REGISTRY["presets"]) | {"custom"}
        save = config["jobs"]["save"]
        assert "github.ref == 'refs/heads/main'" in save["if"]
        assert save["permissions"] == {"contents": "write"}
        assert "needs.save.outputs.commit" in build["steps"][0]["with"]["ref"]
        assert "needs.save.result == 'success'" in build["if"]


def test_artifact_contents() -> None:
    """Both paths use the same board and checksum rules."""
    action = (ROOT / ".github/actions/compile/action.yml").read_text()
    assert "pio run" in action and "tasmota32.factory.bin" in action and "SHA256SUMS" in action
    for step in yaml.safe_load(action)["runs"]["steps"]:
        if "uses" in step:
            assert len(step["uses"].split("@")[1]) == 40
        else:
            assert step["shell"] == "bash"
