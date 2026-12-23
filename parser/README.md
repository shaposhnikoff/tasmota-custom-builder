# Tasmota catalog and firmware profiles

Run these commands from `parser/`. Use a clean Tasmota v16.1.0 checkout. The CLI accepts a repository root, a `tasmota/` directory, or a standalone `my_user_config.h` for a partial scan. The output directory must have no existing catalog or report.

```sh
export TASMOTA_SOURCE=/path/to/Tasmota
uv sync --locked
uv run --locked python -m tasmota_catalog "$TASMOTA_SOURCE" --overrides overrides.yaml --baselines --out out
uv run --locked pytest -q
uv run --locked ruff check .
uv run --locked ruff format --check .
```

Without `TASMOTA_SOURCE`, pytest skips the upstream integration cases. Tests that exercise preflight require a host C++ preprocessor. Catalog checks in GitHub Actions fetch the pinned sources, run the suite and upload both JSON files.

## Catalog

- `catalog.json` contains the upstream version, a case-sensitive options map and conditional rules in source order. The map contains feature switches and scalar settings. Each variant retains the line number, branch condition and whether the directive is commented out.
- `default` is the unambiguous header declaration. With `--baselines`, `baseline` gives the switch presence after preprocessing each board's configuration headers. A declared default may differ from both board baselines.
- A feature gets inferred requirements when its positive guard has a unique parent in `support_features.ino`. Complex guards stay visible for review. The scanner preserves post-override changes and direct conflicts. It does not evaluate arbitrary C++.
- `overrides.yaml` supplies reviewed titles, categories, interface and unit hints, or explicit links to existing options. Unknown fields and references fail validation.
- `report.json` lists counts, absent sources, expressions, repeated declarations and uncertain guards. The catalog is intended for the upstream tree. Known credentials are masked, but a customized header may still contain private data in other fields or comments.

## Owner-only firmware builds

The browser and both Issue Forms share the pinned catalog. The dispatch and issue workflows check the repository owner and triggering actor. The issue path also checks the author and sender. Only newly opened owner issues start builds. A pull request never starts firmware compilation.

The five presets and browser switches live in `presets.json`. The compiler expands dependencies independently of the page. Regenerate the dependency preview with `uv run --locked python -m tasmota_catalog.browser "$TASMOTA_SOURCE" > ../web/dependencies.json`. CI checks the preview and board-specific Issue Forms against the registry.

Schema 2 starts from a working base and resets unselected valueless feature defaults. The ESP32 stock feature bundle is disabled before the board header. Mandatory board features are made explicit in the profile. The ESP8266 target uses the 1 MB board macro. The advanced Issue Forms also allow comma-separated valueless flags in Enable and Disable. The only scalar input is TelePeriod (0 or 10 to 3600). Keep credentials out of public profiles.

A named manual build commits just the JSON to a new branch and revalidates that commit. Issue and unnamed builds package the JSON in the artifact. Both paths use the same pinned toolchain, override, serial setup patch and checksums. See the [owner instructions](../README.md).

For local reproduction, use a saved GitHub issues event and the generated profile.

```sh
uv run --locked python -m tasmota_catalog.profile issue "$TASMOTA_SOURCE" event.json --overrides overrides.yaml --check
uv run --locked python -m tasmota_catalog.profile header "$TASMOTA_SOURCE" profile.json --overrides overrides.yaml --check
```

Use `--check` and `--baselines` only with trusted source trees. They invoke `c++ -E -dM` with isolated configuration headers, standard board flags and an empty SDK configuration stub. This catches many overrides early. Only the target build exercises the actual SDK, hardware drivers, linker and size limits.

[Workflow diagram](../docs/diagrams/firmware-profile-flow.md)
