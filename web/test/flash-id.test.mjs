import assert from "node:assert/strict";
import { test } from "node:test";
import { ESPLoader, Transport } from "esptool-js";
import { ESP8266ROM } from "esptool-js/lib/targets/esp8266.js";
import { flash } from "../flash.js";

const handlers = { onStatus() {}, onProgress() {}, onLog() {} };

test("ESP8266 reads a 24-bit JEDEC ID through SPI_USR1", async () => {
  const loader = new ESPLoader({
    transport: new Transport({ getInfo: () => ({}) }, false),
    baudrate: 460800,
    terminal: { clean() {}, write() {}, writeLine() {} },
  });
  loader.chip = new ESP8266ROM();
  const { SPI_REG_BASE: base, SPI_USR1_OFFS, SPI_W0_OFFS } = loader.chip;
  // Only the register I/O is simulated. Exercise the actual size detection code.
  const registers = new Map();
  loader.writeReg = async (address, value) => {
    if (address === base && value === 1 << 18) {
      const length = registers.get(base + SPI_USR1_OFFS);
      registers.set(base + SPI_W0_OFFS, length === (23 << 8) ? 0x164020 : 0);
      return;
    }
    registers.set(address, value);
  };
  loader.readReg = async address => registers.get(address) ?? 0;
  assert.equal(await loader.detectFlashSize(), "4MB");
});

test("an unreadable ESP8266 flash chip must stop before any write", async t => {
  t.mock.method(ESPLoader.prototype, "main", async function () { this.chip = new ESP8266ROM(); });
  t.mock.method(ESPLoader.prototype, "readFlashId", async () => 0);
  const write = t.mock.method(ESPLoader.prototype, "writeFlash", async () => {});
  const disconnect = t.mock.method(Transport.prototype, "disconnect", async () => {});
  await assert.rejects(flash({ getInfo: () => ({}) }, new Uint8Array([0xe9]), "esp8266", handlers), /Flash/);
  assert.equal(write.mock.callCount(), 0);
  assert.equal(disconnect.mock.callCount(), 1);
});
