"""Convert owner-submitted issue forms to reviewable profiles and validated headers."""

import argparse
import json
import re
from pathlib import Path

import yaml

from .catalog import build_catalog
from .preflight import check_profile
from .rules import terms

BOARDS = {"esp32", "esp8266"}
REGISTRY = json.loads((Path(__file__).parents[1] / "presets.json").read_text())
FIELDS = {"Sensors", "Features", "Enable", "Disable", "TelePeriod"}
FLAG = re.compile(r"USE_[A-Za-z0-9_]+")
CHECK = re.compile(r"- \[([ xX])\] [^\n]+ \((USE_[A-Za-z0-9_]+)\)")


def sections(body: str) -> dict[str, str]:
    """Validate stable Markdown headings and distinguish unset fields."""
    parts = re.split(r"^### (.+?)\s*$", body.replace("\r\n", "\n"), flags=re.M)
    expected = {"Preset", "Enable", "TelePeriod"} if "Preset" in parts[1::2] else FIELDS
    if parts[0].strip() or len(parts) != 1 + 2 * len(expected) or set(parts[1::2]) != expected:
        raise ValueError("missing, unexpected or duplicate form heading")
    return {
        k: "" if v.strip() == "_No response_" else v.strip()
        for k, v in zip(parts[1::2], parts[2::2], strict=True)
    }


def flags(text: str) -> list[str]:
    """Read comma-separated macro names, never raw C or shell fragments."""
    return [item.strip() for item in text.split(",")] if text else []


def browser_profile(inputs: dict, version: str) -> dict:
    """Limit browser requests to published presets and board-compatible switches."""
    board, preset = inputs["board"], inputs["preset"]
    enabled = flags(inputs.get("features", ""))
    if board not in BOARDS or set(inputs) - {
        "board",
        "preset",
        "features",
        "teleperiod",
        "save_as",
    }:
        raise ValueError("unexpected build inputs")
    save = inputs.get("save_as", "")
    if save and not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,39}", save):
        raise ValueError("invalid profile name")
    period = inputs.get("teleperiod", "")
    if period and (
        not re.fullmatch(r"[0-9]{1,4}", period)
        or not (int(period) == 0 or 10 <= int(period) <= 3600)
    ):
        raise ValueError("TelePeriod must be 0 or 10..3600")
    if preset != "custom":
        if preset not in REGISTRY["presets"] or enabled or save or period:
            raise ValueError("expected an unmodified preset")
        enabled = REGISTRY["presets"][preset]["features"]
    for name in enabled:
        option = REGISTRY["features"].get(name)
        if not option or option.get("board", board) != board:
            raise ValueError(f"unsupported selection for {board}")
    return {
        "schemaVersion": 2,
        "version": version,
        "board": board,
        "preset": preset,
        "enable": enabled,
        "disable": [],
        "settings": {"TELE_PERIOD": int(period)} if period else {},
    }


def read_issue(event: dict, version: str) -> dict:
    """Only the repository owner can use a GitHub Issue to compile firmware."""
    issue = event["issue"]
    owner = event["repository"]["owner"]["login"]
    if not owner or issue["user"]["login"] != owner or event["sender"]["login"] != owner:
        raise ValueError("only the repository owner may request a build")
    match = re.match(r"^\[firmware:(esp32|esp8266)\](?:\s|$)", issue["title"])
    if not match:
        raise ValueError("invalid board prefix")
    fields = sections(issue["body"] or "")
    if "Preset" in fields:
        return browser_profile(
            {
                "board": match[1],
                "preset": fields["Preset"],
                "features": fields["Enable"],
                "teleperiod": fields["TelePeriod"],
            },
            version,
        )
    enabled = flags(fields["Enable"])
    for heading in ("Sensors", "Features"):
        for row in fields[heading].splitlines():
            if not row.strip():
                continue
            check = CHECK.fullmatch(row.strip())
            if not check:
                raise ValueError(f"malformed checkbox under {heading}")
            if check[1].lower() == "x":
                enabled.append(check[2])
    period = fields["TelePeriod"]
    if period and not re.fullmatch(r"[0-9]{1,4}", period):
        raise ValueError("TelePeriod must be a decimal integer")
    return {
        "schemaVersion": 2,
        "preset": "custom",
        "version": version,
        "board": match[1],
        "enable": enabled,
        "disable": flags(fields["Disable"]),
        "settings": {"TELE_PERIOD": int(period)} if period else {},
    }


def validate_keys(profile: dict, catalog: dict) -> None:
    """Check the complete profile shape again before compilation."""
    keys = {"schemaVersion", "version", "board", "enable", "disable", "settings"}
    if type(profile["schemaVersion"]) is not int or profile["schemaVersion"] not in (1, 2):
        raise ValueError("unsupported profile schema")
    if profile["schemaVersion"] == 2:
        keys.add("preset")
        if profile["preset"] != "custom" and profile["preset"] not in REGISTRY["presets"]:
            raise ValueError("unknown preset")
    if set(profile) != keys:
        raise ValueError("unexpected profile keys")
    if profile["board"] not in BOARDS or profile["version"] != catalog["version"]:
        raise ValueError("unsupported board or version")
    settings = profile["settings"]
    if not isinstance(settings, dict) or settings.keys() - {"TELE_PERIOD"}:
        raise ValueError("unsupported setting")
    if "TELE_PERIOD" in settings:
        value = settings["TELE_PERIOD"]
        if (
            "TELE_PERIOD" not in catalog["options"]
            or type(value) is not int
            or not (value == 0 or 10 <= value <= 3600)
        ):
            raise ValueError("TelePeriod must be 0 or 10..3600")
    for key in ("enable", "disable"):
        if not isinstance(profile[key], list) or not all(
            isinstance(s, str) and FLAG.fullmatch(s) for s in profile[key]
        ):
            raise ValueError("expected a list of USE_ flags")


def check_flag(name: str, field: dict, board: str) -> None:
    """Only allow known valueless switches with a compatible declaration."""
    if not FLAG.fullmatch(name) or field.get("type") != "feature" or field.get("deprecated"):
        raise ValueError(f"unknown or unsupported flag {name}")
    other = "ESP32" if board == "esp8266" else "ESP8266"
    if all(other in (terms(v["when"]) or []) for v in field["variants"]):
        raise ValueError(f"{name} is unavailable on {board}")


def normalize(profile: dict, catalog: dict) -> dict:
    """Resolve requirements, preserving explicit opt-outs and rejecting conflicts."""
    validate_keys(profile, catalog)
    options = catalog["options"]
    enabled, disabled = set(profile["enable"]), set(profile["disable"])
    lean = profile["schemaVersion"] == 2
    if lean:
        enabled.update(set(REGISTRY["base"]) - disabled)
        enabled.update(REGISTRY["required"][profile["board"]])
    pending = list(enabled)
    for name in disabled:
        check_flag(name, options.get(name, {}), profile["board"])
    while pending:
        name = pending.pop()
        option = options.get(name, {})
        check_flag(name, option, profile["board"])
        dependencies = set(option.get("requires", []))
        if lean:
            dependencies.update(option.get("implies", []))
        for dependency in dependencies:
            if dependency not in enabled:
                enabled.add(dependency)
                pending.append(dependency)
    for name in sorted(enabled):
        if name in disabled:
            raise ValueError(f"{name} is both required and disabled")
        for conflict in options[name].get("conflicts", []):
            if conflict in enabled or (
                not lean and conflict not in disabled and options[conflict].get("default")
            ):
                raise ValueError(f"{name} conflicts with {conflict}")
        if set(options[name].get("implies", [])) & disabled:
            raise ValueError(f"{name} forces a disabled feature")
    return profile | {"enable": sorted(enabled), "disable": sorted(disabled)}


def render(profile: dict, catalog: dict | None = None) -> str:
    """Render only validated identifiers and bounded integers."""
    lines = ["#ifndef _USER_CONFIG_OVERRIDE_H_", "#define _USER_CONFIG_OVERRIDE_H_"]
    disabled = set(profile["disable"])
    if profile.get("schemaVersion") == 2:
        if not catalog:
            raise ValueError("a catalog is required to reset board defaults")
        # The ESP32 bundle would re-enable its drivers after this override.
        lines.extend(["#undef FIRMWARE_TASMOTA32", "#undef ROTARY_V1"])
        disabled.update(
            name
            for name, field in catalog["options"].items()
            if FLAG.fullmatch(name)
            and field["type"] == "feature"
            and any(v["enabled"] for v in field["variants"])
            and name not in profile["enable"]
        )
    for name in sorted(disabled):
        lines.append(f"#undef {name}")
    for name in profile["enable"]:
        lines.extend([f"#ifndef {name}", f"#define {name}", "#endif"])
    for key, value in profile["settings"].items():
        lines.extend([f"#undef {key}", f"#define {key} {value}"])
    return "\n".join([*lines, "#endif", ""])


def main() -> None:
    """Read a GitHub event or an approved JSON file and write only the requested output."""
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("command", choices=("issue", "dispatch", "header"))
    cli.add_argument("source", type=Path)
    cli.add_argument("payload", type=Path)
    cli.add_argument("--overrides", type=Path, help="Reviewed YAML metadata")
    cli.add_argument("--check", action="store_true", help="Preprocess trusted Tasmota headers")
    args = cli.parse_args()
    try:
        catalog, report = build_catalog(args.source, args.overrides)
        if (
            not catalog["version"]
            or "tasmota_support/support_features.ino" in report["missingSources"]
        ):
            raise ValueError("a versioned Tasmota source tree with feature guards is required")
        data = json.loads(args.payload.read_text())
        if args.command == "issue":
            data = read_issue(data, catalog["version"])
        elif args.command == "dispatch":
            data = browser_profile(data["inputs"], catalog["version"])
        profile = normalize(data, catalog)
        if args.command == "header" and profile != data:
            raise ValueError("review the sorted, fully expanded profile")
        header = render(profile, catalog)
        if args.check:
            check_profile(args.source, profile, header)
        print(header.rstrip() if args.command == "header" else json.dumps(profile, indent=2))
    except (KeyError, TypeError, OSError, ValueError, yaml.YAMLError) as exc:
        cli.error(str(exc))


if __name__ == "__main__":
    main()
