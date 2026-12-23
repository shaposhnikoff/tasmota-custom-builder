# Tasmota Catalog Implementation Plan

**Goal** — Generate a versioned JSON catalog and a review report from a local Tasmota checkout.

**Architecture** — A source scanner retains conditional declarations. A separate pass collects feature guards, conflicts and firmware changes. A CLI exports a deterministic, data-only catalog for a future browser renderer.

**Tech stack** — Python 3.13, uv, PyYAML, pytest and Ruff in `parser/`.

## 1. Source scanner

- [x] Exercise commented flags, literals, sections, conditional branches and overrides in `parser/tests/test_catalog.py`.
- [x] Implement lexical scanning in `parser/tasmota_catalog/source.py`. Fail on unbalanced preprocessor blocks.
- [x] Keep line references, merge by case-sensitive name and withhold sensitive defaults.

## 2. Catalog and rules

- [x] Test BME68x, alternative guards, #error, Autoconf, profile changes and invalid metadata.
- [x] Build `parser/tasmota_catalog/catalog.py` and `parser/overrides.yaml`. Keep declaration conditions distinct from requirements and separate from compiler dumps.

## 3. CLI and acceptance

- [x] Implement `parser/tasmota_catalog/__main__.py`. Exercise a local tree, a standalone header and an invalid input.
- [x] From `parser/` run `uv run --locked pytest`, `uv run --locked ruff check .` and `uv run --locked ruff format --check .`.
- [x] Generate the catalog twice from v16.1.0 and compare the JSON. Inspect review items and verify declared dependencies. Document scope, usage and flow.

## 4. Owner-submitted profiles

- [x] Implement board-specific forms in `.github/ISSUE_TEMPLATE/` and round-trip their Markdown through `parser/tasmota_catalog/profile.py`.
- [x] Reject invalid identifiers, conflicting switches, out-of-range values and settings overruled by the board headers.
- [x] Separate profile preparation from the post-merge container build in `.github/workflows/firmware-profile.yml`.
- [x] Validate the isolated header check and both issue forms against v16.1.0. Run `actionlint` for the workflows.

## 5. Presets and browser installation

- [ ] Compare identical ESP32 builds before changing any flags. Check the cache and image digest.
- [ ] Keep Wi-Fi, Web UI, OTA, GPIO, relays, MQTT TLS, Rules and timers. Check every preset against the two pinned board headers.
- [ ] Use a shared registry for presets, browser options and validated dispatch inputs. Keep the owner merge gate for issues.
- [ ] Compile on both targets. Record the effective switches, actual flash usage and hashes.
- [ ] Check exact run selection, artifact integrity, chip compatibility and USB failure paths without writing to hardware.

The stock form only emits positive defines. The stock ESP32 board header then enables its sensor bundle after the override. The expected result is a much smaller active switch set. Library compilation lines alone cannot establish what was linked.

ESP32 run 51438499999 failed at link time. Without USE_WEBCLIENT_HTTPS the regular Arduino OTA updater references missing mbedTLS SHA-512 symbols. Restore Tasmota's HTTPClientLight OTA path for ESP32 and retest the binary. ESP8266 run 51438500175 succeeded with the 1 MB configuration.
