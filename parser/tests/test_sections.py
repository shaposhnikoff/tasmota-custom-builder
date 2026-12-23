"""Verify category extraction from Tasmota's two heading styles."""

from pathlib import Path

from tasmota_catalog.catalog import build_catalog


def test_decorated_headings(tmp_path: Path) -> None:
    """Repeated category banners must take effect before the next option."""
    source = tmp_path / "my_user_config.h"
    source.write_text(r"""// -- PID and Timeprop ---------------- // Footnote
#define USE_PID
// -- End of general directives ----------
/***********************\
 * ESP32 only features
\***********************/
#ifdef ESP32
#define USE_AUTOCONF
#endif
""")
    data, _ = build_catalog(source)
    assert data["options"]["USE_PID"]["category"] == "PID and Timeprop"
    assert data["options"]["USE_AUTOCONF"]["category"] == "ESP32 only features"


def test_private_values_and_public_template(tmp_path: Path) -> None:
    """Private settings must stay hidden while public template examples remain usable."""
    source = tmp_path / "my_user_config.h"
    source.write_text(
        '#define USER_TEMPLATE "{}"\n#define USE_MQTT_AZURE_DPS_PRESHAREDKEY "private-value"\n'
    )
    data, _ = build_catalog(source)
    assert data["options"]["USER_TEMPLATE"]["default"] == "{}"
    assert "private-value" not in str(data)
