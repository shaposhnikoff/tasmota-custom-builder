"""Optional host-header checks on trusted, version-pinned Tasmota sources."""

import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from .catalog import PROFILES

PLATFORM = {"esp32": ["-DESP32", "-DFIRMWARE_TASMOTA32"], "esp8266": ["-DESP8266", "-DESP8266_1M"]}


def macros(source: Path, board: str, override: str = "") -> dict[str, str]:
    """Preprocess isolated copies of the config headers without the real ESP SDK."""
    root = source / "tasmota" if (source / "tasmota").is_dir() else source
    with tempfile.TemporaryDirectory() as temp:
        folder = Path(temp)
        for name in ("my_user_config.h", *PROFILES):
            shutil.copyfile(root / name, folder / Path(name).name)
        (folder / "sdkconfig.h").touch()
        (folder / "user_config_override.h").write_text(override)
        result = subprocess.run(
            [
                "c++",
                "-E",
                "-dM",
                "-x",
                "c++",
                "-nostdinc",
                *PLATFORM[board],
                "-DUSE_CONFIG_OVERRIDE",
                "-include",
                "my_user_config.h",
                "-include",
                "tasmota_configurations.h",
                "-",
            ],
            cwd=folder,
            input="",
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
    if result.returncode:
        # Diagnostics can contain credentials from customized headers.
        raise ValueError(f"{board}: preprocessor rejected this configuration")
    return dict(re.findall(r"^#define (\w+)[ \t]*(.*)$", result.stdout, re.M))


def add_baselines(source: Path, catalog: dict) -> None:
    """Expose only boolean switch presence, never raw compiler macro dumps."""
    for board in PLATFORM:
        active = macros(source, board)
        for name, field in catalog["options"].items():
            if field["type"] == "feature" and not field.get("sensitive"):
                field.setdefault("baseline", {})[board] = name in active


def check_profile(source: Path, profile: dict, override: str) -> None:
    """Reject selections that the board or post-override directives reverse."""
    active = macros(source, profile["board"], override)
    mismatches = set(profile["enable"]) - active.keys()
    mismatches.update(set(profile["disable"]) & active.keys())
    for name, value in profile["settings"].items():
        if active.get(name) != str(value):
            mismatches.add(name)
    if mismatches:
        raise ValueError("Tasmota overrides requested values for " + ", ".join(sorted(mismatches)))
