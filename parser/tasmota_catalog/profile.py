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
FIELDS = {"Sensors", "Features", "Enable", "Disable", "TelePeriod"}
FLAG = re.compile(r"USE_[A-Za-z0-9_]+")
CHECK = re.compile(r"- \[([ xX])\] [^\n]+ \((USE_[A-Za-z0-9_]+)\)")


def sections(body: str) -> dict[str, str]:
    """Validate stable Markdown headings and distinguish unset fields."""
    parts = re.split(r"^### (.+?)\s*$", body.replace("\r\n", "\n"), flags=re.M)
    if parts[0].strip() or len(parts) != 1 + 2 * len(FIELDS) or set(parts[1::2]) != FIELDS:
        raise ValueError("missing, unexpected or duplicate form heading")
    return {
        k: "" if v.strip() == "_No response_" else v.strip()
        for k, v in zip(parts[1::2], parts[2::2], strict=True)
    }


def flags(text: str) -> list[str]:
    """Read comma-separated macro names, never raw C or shell fragments."""
    return [item.strip() for item in text.split(",")] if text else []


def read_issue(event: dict, version: str) -> dict:
    """Accept only a repository owner's own issue and edits."""
    owner = event["repository"]["owner"]["login"]
    issue = event["issue"]
    if not owner or owner != event["sender"]["login"] or owner != issue["user"]["login"]:
        raise ValueError("only the repository owner may request a build")
    match = re.match(r"^\[firmware:(esp32|esp8266)\](?:\s|$)", issue["title"])
    if not match:
        raise ValueError("invalid board prefix")
    fields = sections(issue["body"] or "")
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
        "schemaVersion": 1,
        "version": version,
        "board": match[1],
        "enable": enabled,
        "disable": flags(fields["Disable"]),
        "settings": {"TELE_PERIOD": int(period)} if period else {},
    }


def validate_keys(profile: dict, catalog: dict) -> None:
    """Check the complete profile shape again at the merge boundary."""
    if set(profile) != {"schemaVersion", "version", "board", "enable", "disable", "settings"}:
        raise ValueError("unexpected profile keys")
    if type(profile["schemaVersion"]) is not int or profile["schemaVersion"] != 1:
        raise ValueError("unsupported profile schema")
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
    pending = list(enabled)
    for name in disabled:
        check_flag(name, options.get(name, {}), profile["board"])
    while pending:
        name = pending.pop()
        option = options.get(name, {})
        check_flag(name, option, profile["board"])
        for dependency in option.get("requires", []):
            if dependency not in enabled:
                enabled.add(dependency)
                pending.append(dependency)
    for name in sorted(enabled):
        if name in disabled:
            raise ValueError(f"{name} is both required and disabled")
        for conflict in options[name].get("conflicts", []):
            if conflict in enabled or (
                conflict not in disabled and options[conflict].get("default")
            ):
                raise ValueError(f"{name} conflicts with {conflict}")
        if set(options[name].get("implies", [])) & disabled:
            raise ValueError(f"{name} forces a disabled feature")
    return profile | {"enable": sorted(enabled), "disable": sorted(disabled)}


def render(profile: dict) -> str:
    """Render only validated identifiers and bounded integers."""
    lines = ["#ifndef _USER_CONFIG_OVERRIDE_H_", "#define _USER_CONFIG_OVERRIDE_H_"]
    for name in profile["disable"]:
        lines.append(f"#undef {name}")
    for name in profile["enable"]:
        lines.extend([f"#ifndef {name}", f"#define {name}", "#endif"])
    for key, value in profile["settings"].items():
        lines.extend([f"#undef {key}", f"#define {key} {value}"])
    return "\n".join([*lines, "#endif", ""])


def main() -> None:
    """Read a GitHub event or an approved JSON file and write only the requested output."""
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("command", choices=("issue", "header"))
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
        from_issue = args.command == "issue"
        profile = normalize(read_issue(data, catalog["version"]) if from_issue else data, catalog)
        if not from_issue and profile != data:
            raise ValueError("review the sorted, fully expanded profile")
        header = render(profile)
        if args.check:
            check_profile(args.source, profile, header)
        print(json.dumps(profile, indent=2) if from_issue else header.rstrip())
    except (KeyError, TypeError, OSError, ValueError, yaml.YAMLError) as exc:
        cli.error(str(exc))


if __name__ == "__main__":
    main()
