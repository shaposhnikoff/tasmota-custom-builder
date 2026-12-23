"""Classify object-like settings and retain all source alternatives."""

import json
import math
import re

from .source import Directive

NAME = re.compile(r"([A-Za-z_]\w*)(?:\s+(.+))?$")
SENSITIVE = re.compile(
    r"(?:^|_)(?:PASS(?:WORD|PHRASE)?|PWD|TOKEN|SECRET|SSID|BSSID|PSK|"
    r"USERNAME|USER|PRIVATE_KEY|API_KEY|PRESHAREDKEY|ACCESS_KEY|CLIENT_KEY)\d*(?:_|$)"
)
COMMAND = re.compile(r"^\[([A-Za-z][A-Za-z0-9]*(?: \d+)?)\]\s*(.*)")
RANGE = re.compile(r"\b0\s*=\s*disable,\s*(\d+)\s*-\s*(\d+)\s+(seconds|minutes)\b", re.I)
SIZE = re.compile(r"\+(\d+(?:\.\d+)?)k(\d*)\s+code\b", re.I)


def literal(raw: str) -> tuple[str, object]:
    """Interpret simple scalar literals only. Leave C++ expressions unevaluated."""
    if not raw:
        return "feature", True
    if raw in ("true", "false"):
        return "boolean", raw == "true"
    if re.fullmatch(r"[+-]?(?:0[xX][a-fA-F0-9]+|0[bB][01]+|0|[1-9][0-9]*)[uUlL]*", raw):
        return "integer", int(raw.rstrip("uUlL"), 0)
    if re.fullmatch(r"[+-]?(?:\d+\.\d*|\.\d+)(?:[eE][+-]?\d+)?[fF]?", raw):
        number = float(raw.rstrip("fF"))
        if math.isfinite(number):
            return "number", number
    if raw.startswith('"'):
        try:
            return "string", json.loads(raw)
        except json.JSONDecodeError:
            pass
    if re.fullmatch(r"[A-Za-z_]\w*", raw):
        return "symbol", raw
    return "expression", raw


def documentation(comment: str) -> dict:
    """Extract hints only for recognized Tasmota documentation formats."""
    result = {}
    if match := COMMAND.match(comment):
        if match[1].lower() in ("deprecated", "obsolete"):
            result["deprecated"] = True
        elif not match[1].startswith(("I2cDriver", "DisplayModel")):
            result["command"] = match[1]
        comment = match[2]
    if match := RANGE.search(comment):
        result.update(
            min=int(match[1]),
            max=int(match[2]),
            unit=match[3].lower(),
            specialValues={"0": "disable"},
        )
    if match := SIZE.search(comment):
        result["estimatedFlashKB"] = float(match[1] + ("." + match[2] if match[2] else ""))
    if comment:
        result["description"] = comment
    return result


def is_sensitive(name: str) -> bool:
    """Omit private values even when the supplied config has local changes."""
    return name != "USER_TEMPLATE" and bool(SENSITIVE.search(name))


def add_declaration(options: dict, row: Directive, review: list) -> None:
    """Group declarations by name, retaining their source conditions and values."""
    match = NAME.fullmatch(row.arg)
    if not match:
        review.append({"line": row.line, "reason": "unsupported declaration"})
        return
    name, raw = match.groups()
    kind, value = literal(raw or "")
    sensitive = is_sensitive(name)
    if name not in options:
        options[name] = {
            "name": name,
            "category": row.category,
            "section": row.section,
            "type": kind,
            "variants": [],
            **({"sensitive": True} if sensitive else documentation(row.comment)),
        }
    field = options[name]
    variant = {"line": row.line, "when": row.when, "enabled": not row.disabled, "type": kind}
    if not sensitive:
        variant["value"] = value
        if raw:
            variant["raw"] = raw
    if field["variants"]:
        variant["category"] = row.category
        if row.comment and not sensitive:
            variant["comment"] = row.comment
        if field["type"] != kind:
            field["type"] = "mixed"
    field["variants"].append(variant)


def finalize_fields(options: dict, review: list) -> None:
    """Expose source defaults only when unambiguous and safe for serialization."""
    for name, field in options.items():
        variants = field["variants"]
        if len(variants) > 1:
            review.append(
                {
                    "name": name,
                    "reason": "alternative declarations",
                    "lines": [v["line"] for v in variants],
                }
            )
            continue
        item = variants[0]
        if field["type"] == "expression":
            review.append({"name": name, "reason": "C expression"})
        if field.get("sensitive") or item["when"] not in ("", f"!defined({name})"):
            continue
        if field["type"] == "feature":
            field["default"] = item["enabled"]
        elif item["enabled"]:
            field["default"] = item["value"]
