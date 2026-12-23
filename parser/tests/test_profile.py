"""Verify author-submitted issues and strict profile-to-header conversion."""

import json
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

from tasmota_catalog.profile import REGISTRY

ROOT = Path(__file__).resolve().parents[2]
BODY = """### Sensors

- [x] BME680 / BME688 (USE_BME68X)
- [ ] BH1750 (USE_BH1750)

### Features

- [X] MQTT over TLS (USE_MQTT_TLS)

### Enable

_No response_

### Disable

USE_IR_REMOTE

### TelePeriod

60
"""
HEADER = """#define TELE_PERIOD 300 // [TelePeriod] Telemetry (0 = disable, 10 - 3600 seconds)
#define USE_I2C
//#define USE_BMP
//#define USE_BME68X
//#define USE_BH1750
//#define USE_MQTT_TLS
#define USE_IR_REMOTE
#define USE_RULES
#define USE_WEBSERVER
#define USE_UNISHOX_COMPRESSION
#define USE_TIMERS
#define USE_TIMERS_WEB
#define USE_MQTT_TLS_ECDSA
#define USE_MQTT_TLS_SHA384
//#define USE_PING
//#define USE_SPI
//#define USE_SDCARD
//#define USE_SCRIPT
#ifdef ESP32
#define USE_WEBCLIENT_HTTPS
#define USE_BERRY
#endif
#include "user_config_override.h"
#if defined(USE_RULES) && defined(USE_SCRIPT)
#error "Conflict"
#endif
"""


@pytest.fixture
def tree(tmp_path: Path) -> Path:
    """Create a tiny upstream tree with a multi-level dependency."""
    folder = tmp_path / "tasmota"
    (folder / "include").mkdir(parents=True)
    (folder / "tasmota_support").mkdir()
    (folder / "my_user_config.h").write_text(HEADER)
    (folder / "include/tasmota_version.h").write_text(
        "const uint32_t TASMOTA_VERSION = 0x10010000;"
    )
    (folder / "tasmota_support/support_features.ino").write_text(
        "#ifdef USE_I2C\n#endif\n#if defined(USE_I2C) && defined(USE_BMP)\n#endif\n"
        "#if defined(USE_I2C) && defined(USE_BMP) && defined(USE_BME68X)\n#endif\n"
    )
    return tmp_path


def cli(tree: Path, command: str, data: dict) -> subprocess.CompletedProcess[str]:
    """Send a synthetic event or profile through the offline CLI."""
    source = tree / "payload.json"
    source.write_text(json.dumps(data))
    return subprocess.run(
        [sys.executable, "-m", "tasmota_catalog.profile", command, str(tree), str(source)],
        capture_output=True,
        text=True,
        check=False,
    )


def event(body: str = BODY, board: str = "esp8266", user: str = "owner") -> dict:
    """Represent the identity fields emitted by the GitHub issues event."""
    return {
        "repository": {"owner": {"login": "owner"}},
        "sender": {"login": user},
        "issue": {
            "user": {"login": "owner"},
            "number": 42,
            "title": f"[firmware:{board}] Test",
            "body": body,
        },
    }


def test_issue_round_trip(tree: Path) -> None:
    """Record dependencies in the reviewed JSON and render the same flags on merge."""
    issue = cli(tree, "issue", event())
    assert issue.returncode == 0, issue.stderr
    profile = json.loads(issue.stdout)
    assert profile["board"] == "esp8266"
    assert set(profile["enable"]) == set(REGISTRY["base"]) | {"USE_BME68X", "USE_BMP", "USE_I2C"}
    assert profile["disable"] == ["USE_IR_REMOTE"]
    result = cli(tree, "header", profile)
    assert result.returncode == 0, result.stderr
    assert "#undef TELE_PERIOD\n#define TELE_PERIOD 60" in result.stdout
    assert "#define USE_BMP\n" in result.stdout
    assert "#undef USE_IR_REMOTE\n" in result.stdout
    assert "USE_BH1750" not in result.stdout


@pytest.mark.parametrize(
    "invalid",
    [
        event(user="other-editor"),
        event(board="esp32s3"),
        event(BODY.replace("60", "5")),
        event(BODY.replace("USE_IR_REMOTE", "USE_I2C")),
        event(BODY + "\n### Enable\nUSE_SCRIPT"),
        event(BODY.replace("_No response_", "USE_BERRY")),
        event(BODY.replace("_No response_", "USE_SCRIPT")),
        event(BODY.replace("_No response_", "USE_MISSING")),
        event(BODY.replace("_No response_", "USE_BMP\n#include <file>")),
        event(BODY.replace("_No response_", "MQTT_PASS")),
    ],
)
def test_invalid_issue(tree: Path, invalid: dict) -> None:
    """Reject untrusted identities, malformed values and incompatible settings."""
    result = cli(tree, "issue", invalid)
    assert result.returncode != 0 and not result.stdout
    assert "error:" in result.stderr and "Traceback" not in result.stderr


def test_browser_request_is_owner_only(tree: Path) -> None:
    """A visitor cannot trigger a build using a valid preset."""
    request = event(
        "### Preset\n\nbasic\n\n### Enable\n\n_No response_\n\n### TelePeriod\n\n_No response_",
        user="visitor",
    )
    request["issue"]["user"]["login"] = "visitor"
    assert cli(tree, "issue", request).returncode != 0
    request["sender"]["login"] = request["issue"]["user"]["login"] = "owner"
    result = cli(tree, "issue", request)
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["preset"] == "basic"
    request["issue"]["body"] = request["issue"]["body"].replace("_No response_", "USE_BMP", 1)
    assert cli(tree, "issue", request).returncode != 0


@pytest.mark.parametrize(
    "change",
    [
        {"enable": ["USE_BMP"]},
        {"disable": ["USE_SPI\n#define OTHER"]},
        {"settings": {"TELE_PERIOD": True}},
        {"board": "esp32; exit"},
        {"version": "dev"},
        {"password": "secret"},
    ],
)
def test_revalidate_merged_profile(tree: Path, change: dict) -> None:
    """An edited PR must not bypass validation or silently expand the requested profile."""
    good = json.loads(cli(tree, "issue", event()).stdout)
    result = cli(tree, "header", good | change)
    assert result.returncode != 0 and "error:" in result.stderr and not result.stdout


@pytest.mark.parametrize("board", ["esp32", "esp8266"])
def test_real_form_fields_match_parser(tree: Path, board: str) -> None:
    """Render both YAML forms as GitHub-style Markdown, including empty fields."""
    template = ROOT / ".github/ISSUE_TEMPLATE" / f"firmware-{board}.yml"
    form = yaml.safe_load(template.read_text())
    assert form["title"].startswith(f"[firmware:{board}]")
    sections = []
    for field in form["body"]:
        if field["type"] == "markdown":
            continue
        attrs = field["attributes"]
        value = "_No response_"
        if field["type"] == "checkboxes":
            value = "\n".join("- [ ] " + item["label"] for item in attrs["options"])
        sections.append(f"### {attrs['label']}\n\n{value}")
    result = cli(tree, "issue", event("\r\n\r\n".join(sections), board))
    assert result.returncode == 0, result.stderr
    assert set(json.loads(result.stdout)["enable"]) == set(
        REGISTRY["base"] + REGISTRY["required"][board]
    )
