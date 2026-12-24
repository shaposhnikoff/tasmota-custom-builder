export const maxChars = 128 * 1024;

export function appendLog(previous, chunk) {
  return (previous + chunk).slice(-maxChars);
}

/** Own the reader for one session. Never send commands or open a writer. */
export async function readSerial(port, baudRate, signal, output) {
  if (signal.aborted) return;
  await port.open({ baudRate });
  try {
    if (signal.aborted) return;
    const decoder = new TextDecoder();
    const reader = port.readable.getReader();
    const cancel = () => reader.cancel().catch(() => {});
    signal.addEventListener("abort", cancel, { once: true });
    try {
      output.connected();
      while (!signal.aborted) {
        const { value, done } = await reader.read();
        if (done) break;
        output.text(decoder.decode(value, { stream: true }));
      }
      const tail = decoder.decode();
      if (tail) output.text(tail);
    } finally {
      signal.removeEventListener("abort", cancel);
      reader.releaseLock();
    }
  } finally {
    await port.close();
  }
}

export function setupMonitor(serialAvailable, onLock) {
  const $ = id => document.getElementById(id);
  const connect = $("monitor-connect");
  const pause = $("monitor-pause");
  const speed = $("monitor-speed");
  const output = $("monitor-output");
  const status = $("monitor-state");
  let session;
  let text = "";
  let paused = false;
  let timer;

  function render() {
    clearTimeout(timer);
    timer = null;
    if (paused) return;
    output.textContent = text;
    if ($("monitor-follow").checked) output.scrollTop = output.scrollHeight;
    $("monitor-save").disabled = !text;
    $("monitor-clear").disabled = !text;
  }

  function append(chunk) {
    if (!chunk) return;
    text = appendLog(text, chunk);
    if (!timer && !paused) timer = setTimeout(render, 80);
  }

  function setPaused(value) {
    paused = value;
    pause.textContent = paused ? "Продолжить" : "Пауза";
    pause.setAttribute("aria-pressed", String(paused));
    render();
  }

  function message(label, kind = "") {
    status.textContent = label;
    status.dataset.kind = kind;
  }

  function connected() {
    text = "";
    setPaused(false);
    connect.disabled = pause.disabled = false;
    connect.textContent = "Отключить";
    message(`Подключено · ${speed.value} бод`, "ok");
  }

  async function start() {
    session = new AbortController();
    speed.disabled = connect.disabled = true;
    onLock(true);
    message("Выберите USB-порт…");
    try {
      const port = await navigator.serial.requestPort();
      await readSerial(port, Number(speed.value), session.signal, { connected, text: append });
      if (session.signal.aborted) message("Отключено");
      else message("Поток завершён. Подключитесь снова.", "bad");
    } catch (error) {
      if (error.name === "NotFoundError") message("Порт не выбран");
      else message("Порт недоступен. Проверьте кабель и закройте другие терминалы.", "bad");
    } finally {
      session = null;
      setPaused(false);
      pause.disabled = true;
      speed.disabled = connect.disabled = false;
      connect.textContent = "Подключить";
      onLock(false);
    }
  }

  function stop() {
    if (!session) return;
    connect.disabled = true;
    message("Освобождаю порт…");
    session.abort();
  }

  $("monitor-tools").hidden = !serialAvailable;
  if (!serialAvailable) {
    message("Нужен Web Serial");
    $("monitor-help").textContent = "Откройте страницу в Chrome или Edge на компьютере с поддержкой Web Serial.";
    return;
  }
  connect.onclick = () => session ? stop() : start();
  pause.onclick = () => setPaused(!paused);
  $("monitor-follow").onchange = render;
  $("monitor-clear").onclick = () => {
    text = "";
    setPaused(false);
  };
  $("monitor-save").onclick = () => {
    const link = document.createElement("a");
    link.href = URL.createObjectURL(new Blob([output.textContent], { type: "text/plain;charset=utf-8" }));
    link.download = "tasmota-serial.txt";
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 1000);
  };
  $("monitor-jump").onclick = () => {
    $("monitor").open = true;
    $("monitor").scrollIntoView({ block: "start" });
    connect.focus({ preventScroll: true });
  };
  window.addEventListener("pagehide", stop);
}
