import { test } from "node:test";
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { strToU8, zipSync } from "fflate";
import { openFirmware, checkBoard } from "../firmware.js";
import { issueURL, buildFirmware } from "../github.js";
import { ESPLoader, Transport } from "esptool-js";
import { flash } from "../flash.js";

function digest(bytes) {
  return createHash("sha256").update(bytes).digest("hex");
}

function bundle(board = "esp32", options = {}) {
  const profile = { board, version: "16.1.0", schemaVersion: 2, preset: "basic", enable: ["USE_RULES"] };
  const files = { "profile.json": strToU8(JSON.stringify(profile)) };
  const ota = new Uint8Array([0xe9, 1, 2, 3]);
  if (board === "esp32") {
    files["tasmota32.bin"] = ota;
    const factory = new Uint8Array(0xe0000 + ota.length);
    factory[0x1000] = 0xe9;
    factory.set(ota, 0xe0000);
    if (options.wrongPayload) factory[0xe0001]++;
    if (!options.noFactory) files["tasmota32.factory.bin"] = factory;
  } else {
    files["tasmota.bin"] = ota;
  }
  files.SHA256SUMS = strToU8(Object.entries(files).map(([name, bytes]) => digest(bytes) + "  ./" + name).join("\n"));
  if (options.corrupt) ota[2]++;
  return zipSync(files);
}

test("ESP32 uses the factory file even with OTA first, ESP8266 uses one image", async () => {
  const kit = await openFirmware(bundle());
  assert.equal(kit.usb.name, "tasmota32.factory.bin");
  assert.equal(kit.ota.name, "tasmota32.bin");
  assert.equal(kit.usb.data[0x1000], 0xe9);
  const other = await openFirmware(bundle("esp8266"));
  assert.equal(other.usb.name, "tasmota.bin");
  assert.equal(other.usb, other.ota);
});

test("missing factory, corrupt data, wrong target, preset and run digest fail closed", async () => {
  await assert.rejects(openFirmware(bundle("esp32", { noFactory: true })), /factory/);
  await assert.rejects(openFirmware(bundle("esp32", { wrongPayload: true })), /OTA/);
  await assert.rejects(openFirmware(bundle("esp8266", { corrupt: true })), /SHA-256/);
  await assert.rejects(openFirmware(bundle(), { board: "esp8266", preset: "basic" }), /профил/i);
  await assert.rejects(openFirmware(bundle(), { board: "esp32", preset: "climate" }), /профил/i);
  await assert.rejects(openFirmware(bundle(), null, "sha256:bad"), /SHA-256/);
});

test("USB requires the exact target, enough flash and dual core on ESP32", () => {
  checkBoard("esp32", "ESP32", "4MB", [" Dual Core"]);
  checkBoard("esp8266", "ESP8266", "1MB", []);
  for (const chip of ["ESP8266", "ESP32-C3", "ESP32-S3", "ESP32-S2"]) {
    assert.throws(() => checkBoard("esp32", chip, "16MB", [" Dual Core"]));
  }
  assert.throws(() => checkBoard("esp32", "ESP32", "4MB", [" Single Core"]));
  assert.throws(() => checkBoard("esp32", "ESP32", "2MB", [" Dual Core"]));
  assert.throws(() => checkBoard("esp8266", "ESP8266", undefined, []));
  assert.throws(() => checkBoard("esp8266", "ESP32", "8MB", []));
});

test("use a prefilled GitHub issue without credentials", () => {
  const url = issueURL("esp8266", "custom", ["USE_DHT", "USE_DS18x20"], "60", "garden");
  assert.equal(url.origin, "https://github.com");
  assert.equal(url.pathname, "/shaposhnikoff/tasmota-custom-builder/issues/new");
  assert.equal(url.searchParams.get("title"), "[firmware:esp8266] garden");
  assert.equal(url.searchParams.get("body"), "### Preset\n\ncustom\n\n### Enable\n\nUSE_DHT,USE_DS18x20\n\n### TelePeriod\n\n60");
  assert.deepEqual([...url.searchParams.keys()], ["title", "body"]);
});

test("reject a mismatched board before writing and disconnect on both paths", async t => {
  const events = [];
  t.mock.method(ESPLoader.prototype, "main", async function () {
    this.chip = { CHIP_NAME: "ESP32", getChipFeatures: async () => [" Dual Core"] };
  });
  t.mock.method(ESPLoader.prototype, "detectFlashSize", async () => "4MB");
  t.mock.method(ESPLoader.prototype, "writeFlash", async options => {
    assert.equal(options.eraseAll, false);
    assert.equal(options.fileArray[0].address, 0);
    assert.equal(options.fileArray[0].data[0x1000], 0xe9);
    events.push("write");
  });
  t.mock.method(ESPLoader.prototype, "after", async mode => events.push(mode));
  t.mock.method(Transport.prototype, "disconnect", async () => events.push("disconnect"));
  const { usb } = await openFirmware(bundle());
  const handlers = { onStatus() {}, onProgress() {}, onLog() {} };
  const port = { getInfo: () => ({}) };
  await assert.rejects(flash(port, usb.data, "esp8266", handlers), /ESP8266/);
  assert.deepEqual(events, ["disconnect"]);
  await flash(port, usb.data, "esp32", handlers);
  assert.deepEqual(events, ["disconnect", "write", "hard_reset", "disconnect"]);
});

test("dispatch public inputs only and use the exact artifact from this run", async t => {
  const bytes = bundle();
  const inputs = { board: "esp32", preset: "basic", features: "", teleperiod: "", save_as: "" };
  const paths = [];
  t.mock.method(globalThis, "fetch", async (url, options) => {
    const path = new URL(url).pathname.split("/actions/")[1];
    paths.push(path);
    assert.equal(options.headers.Authorization, "Bearer test");
    if (path === "workflows/build.yml/dispatches") {
      assert.deepEqual(JSON.parse(options.body), { ref: "main", inputs });
      return Response.json({ workflow_run_id: 42 });
    }
    if (path === "runs/42") return Response.json({ id: 42, run_attempt: 1, status: "completed", conclusion: "success" });
    if (path === "runs/42/artifacts") return Response.json({ artifacts: [
      { id: 1, name: "firmware-42-0" },
      { id: 2, name: "firmware-42-1", digest: "sha256:" + digest(bytes) },
    ] });
    assert.equal(path, "artifacts/2/zip");
    return new Response(bytes);
  });
  const kit = await buildFirmware("test", inputs, () => {});
  assert.equal(kit.usb.name, "tasmota32.factory.bin");
  assert.equal(paths.length, 4);
});
