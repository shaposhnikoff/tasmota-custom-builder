import assert from "node:assert/strict";
import { test } from "node:test";
import { settingsFrame, provision } from "../settings.js";

const sample = { ssid: "Моя сеть", wifiPassword: "AB;cd123", host: "broker.local", port: "8883",
  user: "client", mqttPassword: "p;ass", tls: true };

function connection(reply) {
  let controller;
  const writes = [];
  return {
    writes,
    async open({ baudRate }) { assert.equal(baudRate, 115200); },
    async close() { this.closed = true; },
    readable: new ReadableStream({ start(c) { controller = c; } }),
    writable: new WritableStream({ write(data) {
      const text = new TextDecoder().decode(data);
      writes.push(text);
      controller.enqueue(new TextEncoder().encode(text === "TCB1?\n" ? reply : "TCB1 OK\r\n"));
    } }),
  };
}

test("encode UTF-8 and command delimiters without creating console commands", () => {
  const frame = settingsFrame(sample);
  assert.match(frame, /^TCB1![0-9a-f,]+\n$/);
  const parts = frame.slice(5).trim().split(",");
  assert.equal(Buffer.from(parts[0], "hex").toString(), sample.ssid);
  assert.equal(Buffer.from(parts[1], "hex").toString(), sample.wifiPassword);
  assert.deepEqual(parts.slice(5), ["8883", "1"]);
  assert.throws(() => settingsFrame({ ...sample, ssid: "a\nb" }));
  assert.throws(() => settingsFrame({ ...sample, ssid: "я".repeat(17) }));
  assert.throws(() => settingsFrame({ ...sample, port: "99999" }));
  assert.throws(() => settingsFrame({ ...sample, wifiPassword: "short" }));
  assert.throws(() => settingsFrame({}));
});

test("send credentials only after a compatible board identifies itself", async () => {
  const ok = connection("TCB1 READY ESP8266\r\n");
  await provision(ok, "esp8266", sample);
  assert.deepEqual(ok.writes, ["TCB1?\n", settingsFrame(sample)]);
  assert.ok(ok.closed);
  const mismatch = connection("TCB1 READY ESP32\r\n");
  await assert.rejects(provision(mismatch, "esp8266", sample), /плат/);
  assert.deepEqual(mismatch.writes, ["TCB1?\n"]);
  assert.ok(mismatch.closed);
});
