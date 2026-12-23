"""Exercise the host preprocessor with small, trusted configuration headers."""

import json
import subprocess
import sys
from pathlib import Path

import pytest


@pytest.fixture
def checkout(tmp_path: Path) -> Path:
    """Model an ESP32 profile defining IR after applying an override."""
    root = tmp_path / "tasmota"
    (root / "include").mkdir(parents=True)
    (root / "tasmota_support").mkdir()
    (root / "tasmota_support/support_features.ino").write_text("#ifdef USE_IR_REMOTE\n#endif\n")
    (root / "include/tasmota_version.h").write_text("const uint32_t TASMOTA_VERSION = 0x10010000;")
    (root / "my_user_config.h").write_text(
        '#define STA_PASS1 "do-not-copy"\n//#define USE_IR_REMOTE\n'
        '#ifdef USE_CONFIG_OVERRIDE\n#include "user_config_override.h"\n#endif\n'
    )
    (root / "include/tasmota_configurations.h").write_text(
        '#ifdef ESP32\n#include "tasmota_configurations_ESP32.h"\n#endif\n'
    )
    (root / "include/tasmota_configurations_ESP32.h").write_text(
        '#include "sdkconfig.h"\n#ifdef FIRMWARE_TASMOTA32\n#define USE_IR_REMOTE\n#endif\n'
    )
    return tmp_path


def test_board_baselines(checkout: Path) -> None:
    """Compute active switches separately for each standard target."""
    output = checkout / "catalog"
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "tasmota_catalog",
            str(checkout),
            "--out",
            str(output),
            "--baselines",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    raw = (output / "catalog.json").read_text()
    assert "do-not-copy" not in raw
    fields = json.loads(raw)["options"]
    assert fields["USE_IR_REMOTE"]["baseline"] == {"esp32": True, "esp8266": False}


@pytest.mark.parametrize("board", ["esp32", "esp8266"])
def test_redefined_switch(checkout: Path, board: str) -> None:
    """Fail when a later board config reverses an explicit request."""
    payload = checkout / "profile.json"
    payload.write_text(
        json.dumps(
            {
                "schemaVersion": 1,
                "version": "16.1.0",
                "board": board,
                "enable": [],
                "disable": ["USE_IR_REMOTE"],
                "settings": {},
            }
        )
    )
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "tasmota_catalog.profile",
            "header",
            str(checkout),
            str(payload),
            "--check",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    if board == "esp32":
        assert result.returncode != 0 and "USE_IR_REMOTE" in result.stderr and not result.stdout
    else:
        assert result.returncode == 0 and "#undef USE_IR_REMOTE" in result.stdout
