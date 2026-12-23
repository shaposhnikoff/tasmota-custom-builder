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
- [x] Validate owner identity and build a new Issue directly in `.github/workflows/firmware-profile.yml`.
- [x] Validate the isolated header check and both issue forms against v16.1.0. Run `actionlint` for the workflows.

## 5. Presets and browser installation

- [x] Compare identical ESP32 builds before changing any flags. Check the cache and image digest.
- [x] Keep Wi-Fi, Web UI, OTA, GPIO, relays, MQTT TLS, Rules and timers. Check every preset against the two pinned board headers.
- [x] Use a shared registry for presets, browser options and validated dispatch inputs. Require the owner on both entry points.
- [x] Compile on both targets. Record the effective switches, actual flash usage and hashes.
- [x] Check exact run selection, artifact integrity, chip compatibility and USB failure paths without writing to hardware.

The original form only emitted positive defines. The stock ESP32 board header then enables its sensor bundle after the override. The expected result is a much smaller active switch set. Library compilation lines alone cannot establish what was linked.

ESP32 run 51438499999 failed at link time. Without USE_WEBCLIENT_HTTPS the regular Arduino OTA updater references missing mbedTLS SHA-512 symbols. Restoring the HTTPClientLight OTA path produced a working image in run 51439611379. ESP8266 run 51438500175 succeeded with the 1 MB configuration.

## 6. Browser and local setup

The original ESP32 profile used 2,242,126 flash bytes. A basic build used 984,166 before the serial setup patch. These are linker measurements. The cold, warm and container control runs took 324, 187 and 289 seconds respectively.

The stock serial command handler echoes input. Handle the local setup frame before that code and send only a fixed acknowledgement. The first build placed the header beside the source sketch, but PlatformIO combines sketches at the root. Move the header beside tasmota.ino. Verify both targets and exercise the receiver with a stub settings pool. Physical flashing requires a board.

Runs 51442388298 and 51442388304 passed with local setup enabled. ESP32 used 985,014 flash bytes and ESP8266 used 515,497. The installer verified both ZIP digests and matched the ESP32 factory payload against the OTA file. Track remaining browser and hardware work in #4.
