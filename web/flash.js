import { ESPLoader, Transport } from "esptool-js";
import { md5 } from "js-md5";
import { checkBoard } from "./firmware.js";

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
    const features = name === "ESP32" ? await loader.chip.getChipFeatures(loader) : [];
    const size = await loader.detectFlashSize();
    checkBoard(chip, name, size, features);
    onStatus(`Записываю прошивку (${name})`);
    await loader.writeFlash({
      fileArray: [{ address: 0x0, data }],
      flashMode: "keep",
      flashFreq: "keep",
      flashSize: "keep",
      eraseAll: false,
      compress: true,
      calculateMD5Hash: (image) => md5(image),
      reportProgress(index, written, size) {
        onProgress(written / size);
      },
    });
    onStatus("Перезапускаю устройство");
    await loader.after("hard_reset");
  } finally {
    await transport.disconnect().catch(() => {});
  }
}
