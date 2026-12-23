"""Guard the permission and event boundaries of the firmware workflow."""

from pathlib import Path

import yaml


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
    assert "pio run" in str(build)
    for job in jobs.values():
        assert int(job["timeout-minutes"]) > 0
        for step in job["steps"]:
            if "uses" in step:
                assert len(step["uses"].split("@")[1]) == 40
