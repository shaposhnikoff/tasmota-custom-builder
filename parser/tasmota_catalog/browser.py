"""Export the transitive dependencies of browser choices from the pinned catalog."""

import json
import sys
from pathlib import Path

from .catalog import build_catalog
from .profile import REGISTRY, browser_profile, normalize


def dependencies(catalog: dict) -> dict[str, list[str]]:
    """Record extra flags beyond those already present in the working base."""
    result = {}
    for board in REGISTRY["required"]:
        inputs = {"board": board, "preset": "custom"}
        base = set(normalize(browser_profile(inputs, catalog["version"]), catalog)["enable"])
        for flag, item in REGISTRY["features"].items():
            if item.get("board", board) != board:
                continue
            request = inputs | {"features": flag}
            profile = normalize(browser_profile(request, catalog["version"]), catalog)
            extra = sorted(set(profile["enable"]) - base - {flag})
            if flag in result and result[flag] != extra:
                raise ValueError(f"board-specific dependency for {flag}")
            result[flag] = extra
    return {key: flags for key, flags in sorted(result.items()) if flags}


if __name__ == "__main__":
    catalog, _ = build_catalog(Path(sys.argv[1]), Path(__file__).parents[1] / "overrides.yaml")
    print(json.dumps(dependencies(catalog), indent=2))
