"""Exercise the pinned Tasmota tree when it is available locally or in CI."""

import json
import os
from pathlib import Path

import pytest
import yaml

from tasmota_catalog.browser import dependencies
from tasmota_catalog.catalog import build_catalog
from tasmota_catalog.preflight import add_baselines, check_profile
from tasmota_catalog.profile import REGISTRY, normalize, read_issue, render

ROOT = Path(__file__).resolve().parents[2]
pytestmark = pytest.mark.skipif("TASMOTA_SOURCE" not in os.environ, reason="supply TASMOTA_SOURCE")


@pytest.mark.parametrize("board", ["esp32", "esp8266"])
def test_all_form_switches(board: str) -> None:
    """Enable each checkbox and verify the generated profile against both header sets."""
    path = ROOT / ".github/ISSUE_TEMPLATE" / f"firmware-{board}.yml"
    form = yaml.safe_load(path.read_text())
    sections = []
    for field in form["body"]:
        attrs = field["attributes"]
        if field["type"] == "markdown":
            continue
        if field["type"] == "checkboxes":
            value = "\n".join("- [x] " + item["label"] for item in attrs["options"])
        else:
            value = "60" if field["id"] == "telemetry" else "_No response_"
        sections.append(f"### {attrs['label']}\n\n{value}")

    owner = {"login": "owner"}
    event = {
        "repository": {"owner": owner},
        "sender": owner,
        "issue": {"title": form["title"] + "Test", "user": owner, "body": "\n\n".join(sections)},
    }
    source = Path(os.environ["TASMOTA_SOURCE"])
    catalog, report = build_catalog(source, ROOT / "parser/overrides.yaml")
    assert catalog["version"] == "16.1.0" and not report["missingSources"]
    assert set(catalog["options"]["USE_BME68X"]["requires"]) == {"USE_BMP", "USE_I2C"}
    profile = normalize(read_issue(event, catalog["version"]), catalog)
    switches = {k for k, v in REGISTRY["features"].items() if v.get("board", board) == board}
    assert switches == set(read_issue(event, catalog["version"])["enable"])
    assert len(switches) >= 50
    assert profile["board"] == board and profile["settings"] == {"TELE_PERIOD": 60}
    assert "USE_I2C" in profile["enable"] and ("USE_BERRY" in profile["enable"]) == (
        board == "esp32"
    )
    assert normalize(profile, catalog) == profile
    check_profile(source, profile, render(profile, catalog))


def test_board_specific_redefinitions() -> None:
    """Exercise a real case where the ESP32 configuration reverses an undef."""
    source = Path(os.environ["TASMOTA_SOURCE"])
    catalog, _ = build_catalog(source)
    add_baselines(source, catalog)
    assert catalog["options"]["USE_BMP"]["baseline"] == {"esp32": True, "esp8266": False}
    profile = {"board": "esp32", "enable": [], "disable": ["USE_IR_REMOTE"], "settings": {}}
    with pytest.raises(ValueError, match="USE_IR_REMOTE"):
        check_profile(source, profile, render(profile))
    profile["board"] = "esp8266"
    check_profile(source, profile, render(profile))


def test_browser_dependencies_match_firmware() -> None:
    """Make the web preview show the same implicit switches as the compiler."""
    source = Path(os.environ["TASMOTA_SOURCE"])
    catalog, _ = build_catalog(source, ROOT / "parser/overrides.yaml")
    assert dependencies(catalog) == json.loads((ROOT / "web/dependencies.json").read_text())
