"""Source-to-catalog tests using isolated synthetic headers."""

import json
import subprocess
import sys
from pathlib import Path

import pytest


def run_cli(source: Path, output: Path, *args: str) -> subprocess.CompletedProcess[str]:
    """Invoke the same command a checkout or a CI job will use."""
    return subprocess.run(
        [sys.executable, "-m", "tasmota_catalog", str(source), "--out", str(output), *args],
        capture_output=True,
        text=True,
        check=False,
    )


def generate(tmp_path: Path, source: str, *args: str) -> tuple[dict, dict]:
    """Write a synthetic source tree and load both JSON artifacts."""
    (tmp_path / "my_user_config.h").write_text(source)
    out = tmp_path / "generated"
    result = run_cli(tmp_path, out, *args)
    assert result.returncode == 0, result.stderr
    return json.loads((out / "catalog.json").read_text()), json.loads(
        (out / "report.json").read_text()
    )


def test_settings_and_escaped_strings(tmp_path: Path) -> None:
    """A URL, an escaped quote and a disabled declaration survive scanning."""
    catalog, _ = generate(
        tmp_path,
        r"""
#ifndef _MY_USER_CONFIG_H_
#define _MY_USER_CONFIG_H_
/*
 * SECTION 1
 */
// -- MQTT - Telemetry --------------------
#define TELE_PERIOD 300 // [TelePeriod] Telemetry (0 = disable, 10 - 3600 seconds)
#define ENDPOINT "https://host/\"//value" // URL
#define MQTT_TLS_ENABLED false
#define MASK 0x000000ff
#define SCALE 2.5f
/* #define OLD 1 */
// REMOVED - #define GONE
// #define USE_DS18x20  // Sensor (+2k6 code)
#endif
""",
    )
    fields = catalog["options"]
    assert set(fields) == {
        "TELE_PERIOD",
        "ENDPOINT",
        "MQTT_TLS_ENABLED",
        "MASK",
        "SCALE",
        "USE_DS18x20",
    }
    tele = fields["TELE_PERIOD"]
    assert tele["category"] == "MQTT - Telemetry"
    assert tele["section"] == 1
    assert tele["command"] == "TelePeriod"
    assert (tele["default"], tele["min"], tele["max"], tele["unit"]) == (300, 10, 3600, "seconds")
    assert tele["specialValues"] == {"0": "disable"}
    assert fields["ENDPOINT"]["default"] == 'https://host/"//value'
    assert fields["MQTT_TLS_ENABLED"]["default"] is False
    assert fields["MASK"]["default"] == 255
    assert fields["SCALE"]["default"] == 2.5
    sensor = fields["USE_DS18x20"]
    assert sensor["estimatedFlashKB"] == 2.6
    assert sensor["type"] == "feature" and sensor["default"] is False


def test_variants_and_multiline_conditions(tmp_path: Path) -> None:
    """Keep alternatives separate and preserve the exact branch semantics."""
    catalog, report = generate(
        tmp_path,
        r"""#if defined(ESP32)
#define PIN 1
#elif defined(ESP8266) && \
    !defined(LITE)
#define PIN 2
#else
#define PIN 3
#endif
#ifdef USE_I2C
//#define USE_DISPLAY
#endif
//#define USE_DISPLAY
#ifndef STA_PASS1
#define STA_PASS1 "hidden-test-value"
#endif
""",
    )
    pin = catalog["options"]["PIN"]
    assert "default" not in pin
    variants = pin["variants"]
    assert [v["value"] for v in variants] == [1, 2, 3]
    assert "!(defined(ESP32))" in variants[1]["when"]
    assert "ESP8266" in variants[2]["when"] and "LITE" in variants[2]["when"]
    assert variants[1]["line"] == 5
    assert "requires" not in catalog["options"]["USE_DISPLAY"]
    assert "hidden-test-value" not in json.dumps([catalog, report])
    assert catalog["options"]["STA_PASS1"]["sensitive"]


def test_guard_evidence_and_overrides(tmp_path: Path) -> None:
    """Distinguish a nested sensor from a disjunction and from a profile override."""
    base = tmp_path / "tasmota_support"
    base.mkdir()
    (base / "support_features.ino").write_text("""#ifdef USE_I2C
  1 |
#endif
#if defined(USE_I2C) && defined(USE_BMP)
  2 |
#endif
#if defined(USE_I2C) && defined(USE_BMP) && defined(USE_BME68X)
  4 |
#endif
#if (defined(USE_I2C) || defined(USE_SPI)) && defined(USE_DISPLAY)
  8 |
#endif
""")
    headers = tmp_path / "include"
    headers.mkdir()
    (headers / "tasmota_version.h").write_text("const uint32_t TASMOTA_VERSION = 0x10010000;")
    (headers / "tasmota_configurations_ESP32.h").write_text(
        "#ifdef FIRMWARE_TASMOTA32\n#define USE_BMP\n#undef USE_SPI\n#endif\n"
    )
    catalog, report = generate(
        tmp_path,
        """#define USE_I2C
//#define USE_SPI
//#define USE_BMP
//#define USE_BME68X
//#define USE_DISPLAY
#define USE_RULES
//#define USE_SCRIPT
#define USE_AUTOCONF
//#define USE_BERRY
#ifdef USE_CONFIG_OVERRIDE
#include "user_config_override.h"
#endif
#if defined(USE_RULES) && defined(USE_SCRIPT)
#error "Incompatible"
#endif
#ifdef USE_AUTOCONF
#ifndef USE_BERRY
#define USE_BERRY
#endif
#endif
""",
    )
    options = catalog["options"]
    assert catalog["version"] == "16.1.0"
    assert set(options["USE_BME68X"]["requires"]) == {"USE_I2C", "USE_BMP"}
    assert "requires" not in options["USE_I2C"]
    assert "requires" not in options["USE_DISPLAY"]
    assert "||" in options["USE_DISPLAY"]["featureGuards"][0]["when"]
    assert options["USE_RULES"]["conflicts"] == ["USE_SCRIPT"]
    assert options["USE_SCRIPT"]["conflicts"] == ["USE_RULES"]
    assert options["USE_AUTOCONF"]["implies"] == ["USE_BERRY"]
    assert options["USE_BERRY"]["default"] is False
    assert any(
        r["op"] == "undef" and r["name"] == "USE_SPI" and "FIRMWARE_TASMOTA32" in r["when"]
        for r in catalog["rules"]
    )
    assert report["counts"]["options"] == len(options)


def test_standalone_and_manual_metadata(tmp_path: Path) -> None:
    """Explicit metadata can describe a device without heuristic guessing."""
    header = tmp_path / "my_user_config.h"
    header.write_text("#define USE_A\n//#define USE_B\n")
    metadata = tmp_path / "overrides.yaml"
    metadata.write_text("USE_B:\n  title: Actuator\n  requires: [USE_A]\n")
    out = tmp_path / "out"
    result = run_cli(header, out, "--overrides", str(metadata))
    assert result.returncode == 0, result.stderr
    option = json.loads((out / "catalog.json").read_text())["options"]["USE_B"]
    assert option["title"] == "Actuator" and option["requires"] == ["USE_A"]
    assert json.loads((out / "report.json").read_text())["missingSources"]


@pytest.mark.parametrize("source", ["#else\n", "#ifdef A\n#define USE_A\n", "#endif\n"])
def test_bad_conditions_fail_before_writing(tmp_path: Path, source: str) -> None:
    """Corrupt guard stacks must not produce a partial catalog."""
    header = tmp_path / "my_user_config.h"
    header.write_text(source)
    result = run_cli(header, tmp_path / "out")
    assert result.returncode != 0 and "my_user_config.h:" in result.stderr
    assert not (tmp_path / "out/catalog.json").exists()


def test_bad_metadata_is_rejected(tmp_path: Path) -> None:
    """Reject an unknown target before exporting an invalid dependency."""
    header = tmp_path / "my_user_config.h"
    header.write_text("#define USE_A\n")
    metadata = tmp_path / "overrides.yaml"
    metadata.write_text("USE_A:\n  requires: [USE_MISSING]\n")
    result = run_cli(header, tmp_path / "out", "--overrides", str(metadata))
    assert result.returncode != 0 and "USE_MISSING" in result.stderr
