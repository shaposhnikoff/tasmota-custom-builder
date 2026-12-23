import { ESPLoader, Transport } from "esptool-js";
import { md5 } from "js-md5";

/** Writes a Tasmota .bin to offset 0x0 and restarts the device. */
export async function flash(port, data, chip, { onStatus, onProgress, onLog }) {
  const transport = new Transport(port, false);
  const loader = new ESPLoader({
    transport,
    baudrate: 460800,
    romBaudrate: 115200,
    terminal: { clean() {}, write: onLog, writeLine: (line) => onLog(`${line}\n`) },
  });
  try {
    onStatus("Подключаюсь к устройству");
    await loader.main();
    const name = loader.chip.CHIP_NAME;
    const isEsp32 = name.startsWith("ESP32");
    const isEsp8266 = name === "ESP8266";
    if (chip === "esp32" && !isEsp32) {
      throw new Error(`Это ${name}, а прошивка собрана для ESP32`);
    }
    if (chip === "esp8266" && !isEsp8266) {
      throw new Error(`Это ${name}, а прошивка собрана для ESP8266`);
    }
    onStatus(`Записываю прошивку (${name})`);
    await loader.writeFlash({
      fileArray: [{ address: 0x0, data }],
      flashMode: "keep",
      flashFreq: "keep",
      flashSize: "keep",
      eraseAll: true,
      compress: true,
      calculateMD5Hash: (image) => md5(image),
      reportProgress(index, written, size) {
        onProgress(index + written / size);
      },
    });
    onStatus("Перезапускаю устройство");
    await loader.after("hard_reset");
  } finally {
    await transport.disconnect().catch(() => {});
  }
}
