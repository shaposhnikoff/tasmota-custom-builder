import test from "node:test";
import assert from "node:assert/strict";
import { readSerial, appendLog, maxChars } from "../monitor.js";

function device() {
  let stream;
  const events = [];
  const port = {
    readable: new ReadableStream({
      start(controller) { stream = controller; },
      cancel() { events.push("cancel"); },
    }),
    get writable() { assert.fail("monitor must not touch the writer"); },
    async open(options) { events.push(options.baudRate); },
    async close() {
      assert.equal(this.readable.locked, false);
      events.push("close");
    },
  };
  return { port, stream, events };
}

test("serial output preserves split UTF-8, line endings and a final partial line", async () => {
  const { port, stream, events } = device();
  const bytes = new TextEncoder().encode("Старт\r\nWIF: connected\npartial");
  const parts = [];
  const done = readSerial(port, 115200, new AbortController().signal, {
    connected() { events.push("connected"); },
    text: chunk => parts.push(chunk),
  });
  for (const byte of bytes) stream.enqueue(Uint8Array.of(byte));
  stream.close();
  await done;
  assert.equal(parts.join(""), "Старт\r\nWIF: connected\npartial");
  assert.deepEqual(events, [115200, "connected", "close"]);
});

test("stop interrupts a pending read, releases its lock and closes the port", async () => {
  const { port, events } = device();
  const stop = new AbortController();
  let ready;
  const connected = new Promise(resolve => { ready = resolve; });
  const done = readSerial(port, 74880, stop.signal, { connected: ready, text: assert.fail });
  await connected;
  stop.abort();
  await done;
  assert.deepEqual(events, [74880, "cancel", "close"]);
});

test("cable loss releases the reader, open failure leaves the existing port alone", async () => {
  const { port, stream, events } = device();
  const monitor = () => readSerial(port, 115200, new AbortController().signal,
    { connected() {}, text: assert.fail });
  stream.error(new Error("unplugged"));
  await assert.rejects(monitor(), /unplugged/);
  assert.deepEqual(events, [115200, "close"]);
  port.open = async () => { throw new Error("busy"); };
  await assert.rejects(monitor(), /busy/);
  assert.deepEqual(events, [115200, "close"]);
});

test("keep recent log data bounded even without line terminators", () => {
  const text = appendLog("first", "x".repeat(maxChars * 2) + "end");
  assert.equal(text.length, maxChars);
  assert.ok(text.endsWith("end"));
});
