"""Check the browser profiles against both real, versioned board headers."""

import os
from pathlib import Path

import pytest

from tasmota_catalog.catalog import build_catalog
from tasmota_catalog.preflight import check_profile, macros
from tasmota_catalog.profile import normalize, read_dispatch, render


@pytest.mark.parametrize("board", ["esp32", "esp8266"])
@pytest.mark.parametrize("preset", ["basic", "thermometer", "climate", "lighting", "energy"])
@pytest.mark.skipif("TASMOTA_SOURCE" not in os.environ, reason="supply TASMOTA_SOURCE")
def test_presets(board: str, preset: str) -> None:
    """Opt into the selected drivers only and preserve the working base."""
    root = Path(os.environ["TASMOTA_SOURCE"])
    catalog, _ = build_catalog(root, Path(__file__).parents[1] / "overrides.yaml")
    raw = read_dispatch({"inputs": {"board": board, "preset": preset}}, catalog["version"])
    profile = normalize(raw, catalog)
    assert normalize(profile, catalog) == profile
    header = render(profile, catalog)
    active = macros(root, board, header).keys()
    check_profile(root, profile, header)
    assert {
        "USE_MQTT_TLS",
        "USE_TLS",
        "USE_WEBSERVER",
        "USE_RULES",
        "USE_TIMERS",
        "USE_TIMERS_WEB",
    } <= active
    assert (
        not {
            "FIRMWARE_MINIMAL",
            "FIRMWARE_TASMOTA32",
            "USE_BERRY",
            "USE_IR_REMOTE",
            "USE_MATTER_DEVICE",
            "USE_AUTOCONF",
            "USE_FTP",
        }
        & active
    )
    assert ("USE_SPI" in active) == (board == "esp32")
    assert ("USE_WEBCLIENT_HTTPS" in active) == (board == "esp32")
    assert ("USE_DS18x20" in active) == (preset in {"thermometer", "climate"})
    assert ("USE_I2C" in active) == (preset == "climate")
    assert ("USE_BMP" in active) == (preset == "climate")
    assert ("USE_LIGHT" in active) == (preset == "lighting")
    assert ("USE_ENERGY_SENSOR" in active) == (preset == "energy")
    assert {
        k
        for k, v in catalog["options"].items()
        if v["type"] == "feature" and k.startswith("USE_") and k in active
    } == set(profile["enable"])


@pytest.mark.parametrize(
    "inputs",
    [
        {"board": "esp32", "preset": "other"},
        {"board": "esp32", "preset": "basic", "features": "USE_BERRY"},
        {"board": "esp8266", "preset": "custom", "features": "USE_BERRY"},
        {"board": "esp32", "preset": "custom", "features": "USE_BMP\n#define X"},
        {"board": "esp32s3", "preset": "basic"},
        {"board": "esp32", "preset": "custom", "save_as": "../main"},
        {"board": "esp32", "preset": "basic", "save_as": "weather"},
        {"board": "esp8266", "preset": "custom", "teleperiod": "5"},
    ],
)
def test_reject_invalid_dispatch(inputs: dict) -> None:
    """Reject unsupported chips, arbitrary names and edits to predefined profiles."""
    with pytest.raises(ValueError):
        read_dispatch({"inputs": inputs}, "16.1.0")


def test_named_custom_dispatch() -> None:
    """Names are storage metadata, never part of the compiled header."""
    inputs = {
        "board": "esp8266",
        "preset": "custom",
        "features": "USE_DHT,USE_BME68X",
        "save_as": "garden-sensor",
        "teleperiod": "60",
    }
    profile = read_dispatch({"inputs": inputs}, "16.1.0")
    assert profile["enable"] == ["USE_DHT", "USE_BME68X"]
    assert profile["settings"] == {"TELE_PERIOD": 60}
    assert "save_as" not in profile
