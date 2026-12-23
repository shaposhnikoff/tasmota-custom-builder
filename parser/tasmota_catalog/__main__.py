"""Command line entry point for the offline catalog generator."""

import argparse
import json
from pathlib import Path

import yaml

from .catalog import build_catalog
from .preflight import add_baselines


def main() -> None:
    """Validate all input before creating a catalog and its report."""
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "source", type=Path, help="Tasmota checkout, tasmota directory or my_user_config.h"
    )
    cli.add_argument("--out", type=Path, required=True, help="New output directory")
    cli.add_argument("--overrides", type=Path, help="Reviewed YAML metadata")
    cli.add_argument(
        "--baselines", action="store_true", help="Preprocess trusted headers for both boards"
    )
    args = cli.parse_args()
    try:
        catalog, report = build_catalog(args.source, args.overrides)
        if args.baselines:
            add_baselines(args.source, catalog)
            report["baselineMethod"] = "host C++ preprocessor with empty sdkconfig.h"
        paths = [args.out / name for name in ("catalog.json", "report.json")]
        if any(p.exists() for p in paths):
            cli.error("output already exists, use a new directory")
        args.out.mkdir(parents=True, exist_ok=True)
        for path, data in zip(paths, (catalog, report), strict=True):
            with path.open("x", encoding="utf-8") as output:
                json.dump(data, output, indent=2, ensure_ascii=False, allow_nan=False)
                output.write("\n")
        print(json.dumps(report["counts"]))
    except (OSError, ValueError, yaml.YAMLError) as exc:
        cli.error(str(exc))


if __name__ == "__main__":
    main()
