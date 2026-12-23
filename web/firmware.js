import { unzipSync } from "fflate";

const MB = 1024 * 1024;
export const maxArchive = 12 * MB;

async function sha256(bytes) {
  const digest = await crypto.subtle.digest("SHA-256", bytes);
  return Array.from(new Uint8Array(digest), b => b.toString(16).padStart(2, "0")).join("");
}

function extract(bytes) {
  if (bytes.length > maxArchive) throw new Error("Слишком большой архив");
  const seen = new Set();
  let total = 0;
  return unzipSync(bytes, {
    filter({ name, originalSize }) {
      if (!["profile.json", "SHA256SUMS", "tasmota32.bin", "tasmota32.factory.bin", "tasmota.bin"].includes(name)) return false;
      total += originalSize;
      if (seen.has(name) || total > maxArchive) throw new Error("Некорректный архив прошивки");
      seen.add(name);
      return true;
    },
  });
}

/** Verify the run digest, profile and exact files before exposing a USB action. */
export async function openFirmware(bytes, expected = null, digest = null) {
  if (digest && "sha256:" + await sha256(bytes) !== digest) throw new Error("SHA-256 архива не совпадает с GitHub");
  const files = extract(bytes);
  const decoder = new TextDecoder();
  const hashes = new Map();
  for (const line of decoder.decode(files.SHA256SUMS).split(/\r?\n/)) {
    const match = line.match(/^([0-9a-f]{64})  (?:\.\/)?([\w.-]+)$/);
    if (match) hashes.set(match[2], match[1]);
  }
  async function checked(name) {
    const data = files[name];
    if (!data?.length) throw new Error(`В архиве нет ${name}`);
    if (await sha256(data) !== hashes.get(name)) throw new Error(`Не совпадает SHA-256 файла ${name}`);
    return { name, data };
  }
  const profile = JSON.parse(decoder.decode((await checked("profile.json")).data));
  const { board, version, preset, enable } = profile;
  if (!["esp32", "esp8266"].includes(board) || version !== "16.1.0" || profile.schemaVersion !== 2 ||
      typeof preset !== "string" || !Array.isArray(enable) ||
      !enable.every(flag => typeof flag === "string" && /^USE_\w+$/.test(flag))) {
    throw new Error("Неизвестный профиль прошивки");
  }
  if (expected && (board !== expected.board || preset !== expected.preset ||
      (expected.features && expected.features.split(",").some(name => !enable.includes(name))) ||
      (expected.teleperiod && profile.settings?.TELE_PERIOD !== Number(expected.teleperiod)))) {
    throw new Error("Профиль сборки отличается от выбранного");
  }
  const ota = await checked(board === "esp32" ? "tasmota32.bin" : "tasmota.bin");
  const usb = board === "esp32" ? await checked("tasmota32.factory.bin") : ota;
  const offset = board === "esp32" ? 0x1000 : 0;
  if (ota.data[0] !== 0xe9 || usb.data[offset] !== 0xe9 ||
      usb.data.length > (board === "esp32" ? 4 : 1) * MB) {
    throw new Error("Неверный формат образа для этой платы");
  }
  // Both artifacts must contain the same app in the pinned tasmota32 layout.
  if (board === "esp32" && (usb.data.length !== 0xe0000 + ota.data.length ||
      !ota.data.every((byte, index) => byte === usb.data[0xe0000 + index]))) {
    throw new Error("В Factory и OTA разные прошивки");
  }
  return { profile, usb, ota };
}

export function checkBoard(board, chip, size, features) {
  if (!["esp32", "esp8266"].includes(board) || chip !== board.toUpperCase()) {
    throw new Error(`Подключена ${chip}, выбран ${board.toUpperCase()}. Запись отменена.`);
  }
  if (board === "esp32" && !features.some(item => item.trim() === "Dual Core")) {
    throw new Error("Нужен двухъядерный ESP32. Запись отменена.");
  }
  const minimum = board === "esp32" ? 4 : 1;
  const mb = Number(/^(\d+)MB$/.exec(size)?.[1]);
  if (!(mb >= minimum)) throw new Error(`Требуется от ${minimum} МБ Flash. Обнаружено ${size ?? "неизвестно"}.`);
}
