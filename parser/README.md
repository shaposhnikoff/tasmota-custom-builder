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

Without `TASMOTA_SOURCE`, pytest skips the three upstream integration cases. Tests that exercise preflight require a host C++ preprocessor. Catalog checks in GitHub Actions fetch the pinned sources, run the suite and upload both JSON files.

## Catalog

- `catalog.json` contains the upstream version, a case-sensitive options map and conditional rules in source order. The map contains feature switches and scalar settings. Each variant retains the line number, branch condition and whether the directive is commented out.
- `default` is the unambiguous header declaration. With `--baselines`, `baseline` gives the switch presence after preprocessing each board's configuration headers. A declared default may differ from both board baselines.
- A feature gets inferred requirements when its positive guard has a unique parent in `support_features.ino`. Complex guards stay visible for review. The scanner preserves post-override changes and direct conflicts. It does not evaluate arbitrary C++.
- `overrides.yaml` supplies reviewed titles, categories, interface and unit hints, or explicit links to existing options. Unknown fields and references fail validation.
- `report.json` lists counts, absent sources, expressions, repeated declarations and uncertain guards. The catalog is intended for the upstream tree. Known credentials are masked, but a customized header may still contain private data in other fields or comments.

## Request a firmware build

1. The repository owner opens **Firmware for ESP32** or **Firmware for ESP8266**. Keep the title prefix and the five Markdown headings. Issues and tracked profiles are public. Keep credentials and arbitrary code out of both.
2. Select common switches or type comma-separated, case-sensitive, valueless `USE_*` names in **Enable** and **Disable**. Unchecked boxes inherit defaults. TelePeriod is the only scalar accepted by the issue flow in this version. It sets the initial default for a new device. Existing flash settings may take precedence.
3. The workflow validates the owner and payload, resolves dependencies and checks the headers. It creates a branch `firmware/issue-N` and a PR containing `profiles/issue-N.json`. Editing the open issue regenerates this file. If a check fails, review the failed run before merging an earlier revision. The repository must allow GitHub Actions to create pull requests.
4. Review the profile. Firmware compilation starts only after the owner merges its same-repository PR into `main`. Closing without merging skips the build. The workflow reads the exact merge commit and validates the profile a second time.
5. Download the seven-day artifact from the **Firmware profile** run. It contains the profile, override, checksums and firmware. ESP32 includes a separate factory image for a clean installation. The existing manual web workflow remains independent.

For local reproduction, use a saved GitHub issues event and the reviewed profile.

```sh
uv run --locked python -m tasmota_catalog.profile issue "$TASMOTA_SOURCE" event.json --overrides overrides.yaml --check
uv run --locked python -m tasmota_catalog.profile header "$TASMOTA_SOURCE" profile.json --overrides overrides.yaml --check
```

Use `--check` and `--baselines` only with trusted source trees. They invoke `c++ -E -dM` with isolated configuration headers, standard board flags and an empty SDK configuration stub. This catches many overrides early. Only the target build exercises the actual SDK, hardware drivers, linker and size limits.

[Workflow diagram](../docs/diagrams/firmware-profile-flow.md)
