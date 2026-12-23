// These bytes travel only over the connected serial port, never through GitHub.
const encoder = new TextEncoder();

function encode(text = "", limit) {
  const bytes = encoder.encode(text);
  if (bytes.length > limit || /[\x00-\x1f\x7f]/.test(text)) {
    throw new Error(`Недопустимый символ или превышен предел в ${limit} байт`);
  }
  return Array.from(bytes, b => b.toString(16).padStart(2, "0")).join("");
}

export function settingsFrame(settings) {
  const { ssid, wifiPassword, host, port, user, mqttPassword, tls } = settings;
  if (!ssid && !host) throw new Error("Заполните Wi-Fi или MQTT");
  if (ssid && encoder.encode(wifiPassword ?? "").length < 8) throw new Error("Пароль Wi-Fi короче 8 байт");
  if (!ssid && wifiPassword) throw new Error("Укажите имя сети");
  if (!host && (user || mqttPassword)) throw new Error("Укажите сервер MQTT");
  if (host && (!/^\d{1,5}$/.test(port) || Number(port) < 2 || Number(port) > 65535)) {
    throw new Error("Укажите порт от 2 до 65535");
  }
  const fields = [
    encode(ssid, 32), encode(wifiPassword, 63), encode(host, 128), encode(user, 64),
    encode(mqttPassword, 64), host ? port : 1883, tls ? 1 : 0,
  ];
  return "TCB1!" + fields.join(",") + "\n";
}

async function readReply(reader) {
  const decoder = new TextDecoder();
  let buffer = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) throw new Error("Нет ответа от платы. Проверьте версию прошивки и порт.");
    buffer += decoder.decode(value, { stream: true });
    const lines = buffer.split(/\r?\n/);
    buffer = lines.pop().slice(-100);
    for (const line of lines) {
      if (/^TCB1 (READY ESP(?:32|8266)|OK|ERROR)$/.test(line)) return line;
    }
  }
}

/** Never log incoming serial data. A normal Tasmota console can echo credentials. */
export async function provision(port, board, settings) {
  const frame = settingsFrame(settings);
  await port.open({ baudRate: 115200 });
  const reader = port.readable.getReader();
  const writer = port.writable.getWriter();
  const timer = setTimeout(() => reader.cancel().catch(() => {}), 15000);
  let retry;
  try {
    const hello = () => writer.write(encoder.encode("TCB1?\n"));
    await hello();
    retry = setInterval(() => hello().catch(() => {}), 1400);
    const reply = await readReply(reader);
    clearInterval(retry);
    if (reply !== "TCB1 READY " + board.toUpperCase()) {
      throw new Error("Ответ платы не соответствует выбранной прошивке. Настройки не отправлены.");
    }
    await writer.write(encoder.encode(frame));
    if (await readReply(reader) !== "TCB1 OK") throw new Error("Плата отклонила настройки");
  } finally {
    clearInterval(retry);
    clearTimeout(timer);
    await reader.cancel().catch(() => {});
    reader.releaseLock();
    writer.releaseLock();
    await port.close().catch(() => {});
  }
}
