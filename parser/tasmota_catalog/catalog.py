"""Build a versioned catalog and its review report from local sources."""

import re
from collections import Counter
from pathlib import Path

import yaml

from .fields import add_declaration, finalize_fields
from .rules import feature_guards, rule
from .source import scan

FEATURES = "tasmota_support/support_features.ino"
PROFILES = ("include/tasmota_configurations.h", "include/tasmota_configurations_ESP32.h")
VERSION = "include/tasmota_version.h"


def read_version(path: Path) -> str | None:
    """Read the packed Tasmota version, including a nonzero development byte."""
    if not path.exists():
        return None
    match = re.search(r"\bTASMOTA_VERSION\s*=\s*0x([a-fA-F0-9]{8})\b", path.read_text())
    if not match:
        raise ValueError(f"{path.name}: unrecognized TASMOTA_VERSION")
    parts = bytes.fromhex(match[1])
    return ".".join(map(str, parts if parts[-1] else parts[:3]))


def apply_metadata(path: Path, options: dict) -> None:
    """Allow reviewed presentation and dependency changes only."""
    data = yaml.safe_load(path.read_text())
    if not isinstance(data, dict):
        raise ValueError("expected a YAML mapping of option names")
    for name, changes in data.items():
        if name not in options or not isinstance(changes, dict):
            raise ValueError(f"invalid metadata for {name}")
        for key, value in changes.items():
            if key in ("title", "category", "interface", "unit"):
                if not isinstance(value, str) or not value.strip():
                    raise ValueError(f"{name}: expected a nonempty {key}")
            elif key in ("requires", "requiresAny", "conflicts", "implies"):
                if not isinstance(value, list):
                    raise ValueError(f"{name}: expected a list for {key}")
                for target in value:
                    if not isinstance(target, str) or target not in options or target == name:
                        raise ValueError(f"{name}: invalid {key} reference {target}")
                if key == "requires":
                    options[name]["requiresSource"] = "metadata"
            else:
                raise ValueError(f"{name}: unsupported key {key}")
            options[name][key] = value


def header_fields(header: Path, options: dict, rules: list, review: list) -> None:
    """Treat definitions after the override include as effects, not user fields."""
    post = False
    for row in scan(header):
        if row.op == "include" and row.arg.strip('"<>') == "user_config_override.h":
            post = True
        if row.op == "define" and not post:
            add_declaration(options, row, review)
        elif effect := rule(row, header.name, options):
            rules.append(effect)
    if not options:
        raise ValueError(f"{header.name}: no user settings found")
    finalize_fields(options, review)


def profile_rules(path: Path, options: dict, rules: list) -> None:
    """Record profile directives in source order, including the ESP32 block."""
    for row in scan(path):
        if row.op == "include" and row.arg.strip('"<>') == Path(PROFILES[1]).name:
            sibling = path.with_name(Path(PROFILES[1]).name)
            if path.name == Path(PROFILES[0]).name and sibling.is_file():
                profile_rules(sibling, options, rules)
        elif effect := rule(row, path.name, options):
            rules.append(effect)


def build_catalog(source: Path, overrides: Path | None = None) -> tuple[dict, dict]:
    """Accept a checkout, a tasmota directory or a single header."""
    if source.is_dir() and (source / "tasmota/my_user_config.h").is_file():
        source = source / "tasmota"
    header = source / "my_user_config.h" if source.is_dir() else source
    root = header.parent
    options, rules, review = {}, [], []
    header_fields(header, options, rules, review)
    missing = [name for name in (VERSION, FEATURES, *PROFILES) if not (root / name).is_file()]
    if FEATURES not in missing:
        feature_guards(root / FEATURES, options, review)
    if PROFILES[0] not in missing:
        profile_rules(root / PROFILES[0], options, rules)
    elif PROFILES[1] not in missing:
        profile_rules(root / PROFILES[1], options, rules)
    if overrides:
        apply_metadata(overrides, options)
    version = read_version(root / VERSION)
    catalog = {"schemaVersion": 1, "version": version, "options": options, "rules": rules}
    counts = {
        "options": len(options),
        "declarations": sum(len(o["variants"]) for o in options.values()),
        "types": dict(Counter(o["type"] for o in options.values())),
        "withRequirements": sum(bool(o.get("requires")) for o in options.values()),
        "rules": len(rules),
        "review": len(review),
    }
    return catalog, {
        "version": version,
        "counts": counts,
        "missingSources": missing,
        "review": review,
    }
