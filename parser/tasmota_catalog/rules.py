"""Derive conservative relationships and preserve conditions for review."""

import re
from collections import defaultdict
from pathlib import Path

from .fields import NAME, is_sensitive
from .source import Directive, scan

DEFINED = re.compile(r"(!?)\s*defined\s*\(\s*(\w+)\s*\)")
PLATFORMS = {"ESP32", "ESP8266"}


def terms(condition: str) -> list[str] | None:
    """Accept only ungrouped conjunctions of defined or negated defined terms."""
    result = []
    for part in condition.split("&&"):
        match = DEFINED.fullmatch(part.strip())
        if not match:
            return None
        result.append(match[1] + match[2])
    return result


def feature_guards(path: Path, options: dict, review: list) -> None:
    """Infer a leaf only if removing one flag yields a unique existing parent guard."""
    groups = set()
    occurrences = defaultdict(list)
    for row in scan(path):
        if row.op != "guard" or not row.when:
            continue
        parts = terms(row.when)
        names = set(re.findall(r"\bUSE_\w+", row.when)) & options.keys()
        group = None
        if parts and all(p in options or p in PLATFORMS for p in parts):
            group = frozenset(parts) - PLATFORMS
            groups.add(group)
        elif len(names) > 1:
            review.append(
                {"file": path.name, "line": row.line, "reason": "complex guard", "when": row.when}
            )
        for name in sorted(names):
            options[name].setdefault("featureGuards", []).append(
                {"line": row.line, "when": row.when}
            )
            occurrences[name].append(group)

    for name, guards in occurrences.items():
        if None in guards:
            continue
        # A shared bus also appears in its own guard. Never invert a dependency.
        common = frozenset.intersection(*guards)
        if len(common) < 2 or common not in groups:
            continue
        leaves = [part for part in common if common - {part} in groups]
        if leaves == [name]:
            options[name]["requires"] = sorted(common - {name})
            options[name]["requiresSource"] = "featureGuards"
        elif common == guards[0]:
            review.append({"name": name, "reason": "ambiguous dependency direction"})


def link(options: dict, name: str, relation: str, target: str) -> None:
    """Attach a unique, addressable edge to the options graph."""
    if name in options and target in options and name != target:
        edges = options[name].setdefault(relation, [])
        if target not in edges:
            edges.append(target)


def rule(row: Directive, filename: str, options: dict) -> dict | None:
    """Capture post-override and profile effects, simplifying safe cases only."""
    if row.disabled or row.op not in ("define", "undef", "error"):
        return None
    result = {"file": filename, "line": row.line, "when": row.when, "op": row.op}
    conditions = terms(row.when)
    if row.op == "error":
        result["message"] = row.arg
        if conditions and len(conditions) == 2:
            left, right = conditions
            link(options, left, "conflicts", right)
            link(options, right, "conflicts", left)
        return result
    match = NAME.fullmatch(row.arg)
    if not match:
        return None
    name, value = match.groups()
    result["name"] = name
    if value and not is_sensitive(name):
        result["raw"] = value
    if row.op == "define" and not value and conditions:
        triggers = [item for item in conditions if item != "!" + name]
        if len(triggers) == 1:
            link(options, triggers[0], "implies", name)
    return result
