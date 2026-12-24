import registry from "../parser/presets.json";
import { dependencyReasons } from "./dependencies.js";
import { issueURL, buildFirmware } from "./github.js";
import { provision, settingsFrame } from "./settings.js";
import { openFirmware, maxArchive } from "./firmware.js";
import { flash } from "./flash.js";
import { library, track } from "./library.js";
import { setupMonitor } from "./monitor.js";

const $ = id => document.getElementById(id);
const preview = location.protocol === "file:";
const serial = !!navigator.serial && window.isSecureContext;
const { presets, features } = registry;
let mode = "preset";
let board = "esp32";
let preset = "basic";
let kit;
let busy = false;
let monitoring = false;
const selected = new Set();
const urls = [];

function element(tag, text, className = "") {
  const el = document.createElement(tag);
  el.textContent = text;
  el.className = className;
  return el;
}

function pressed(id, key, value) {
  for (const button of $(id).querySelectorAll("button")) {
    button.setAttribute("aria-pressed", String(button.dataset[key] === value));
  }
}

function clearResult() {
  kit = null;
  for (const url of urls.splice(0)) URL.revokeObjectURL(url);
  $("downloads").replaceChildren();
  for (const id of ["result", "ready", "progress", "run", "saved", "setup"]) $(id).hidden = true;
  $("settings").reset();
  $("setup").open = false;
  $("setup-status").textContent = "";
  $("confirm").checked = false;
  $("flash").disabled = true;
  $("log").textContent = $("flash-status").textContent = "";
}

function makeCards() {
  for (const [tier, title] of [["minimal", "Минимальные"], ["medium", "Средние"]]) {
    $("presets").append(element("h3", title));
    for (const [id, item] of Object.entries(presets)) {
      if (item.tier !== tier) continue;
      const button = element("button", "", "card");
      button.type = "button";
      button.dataset.preset = id;
      const text = element("span", item.title);
      const names = item.features.map(flag => features[flag].label);
      text.append(element("small", names.join(" · ") || "Базовая прошивка без дополнительных драйверов"));
      button.append(text);
      button.onclick = () => { preset = id; refresh(); };
      $("presets").append(button);
    }
  }
}

function renderFeatures() {
  const query = $("search").value.trim().toLowerCase();
  const groups = new Map();
  $("features").replaceChildren();
  for (const [key, item] of Object.entries(features)) {
    if (item.board && item.board !== board) continue;
    if (!`${key} ${item.label} ${item.group}`.toLowerCase().includes(query)) continue;
    if (!groups.has(item.group)) {
      const details = element("details", "");
      details.open = !!query || groups.size === 0;
      const grid = element("div", "", "options");
      details.append(element("summary", item.group), grid);
      $("features").append(details);
      groups.set(item.group, grid);
    }
    const label = element("label", "", "check");
    label.title = key;
    const input = document.createElement("input");
    input.type = "checkbox";
    input.checked = selected.has(key);
    input.onchange = () => {
      if (input.checked) selected.add(key);
      else selected.delete(key);
      refresh();
    };
    label.append(input, item.label);
    groups.get(item.group).append(label);
  }
  $("nothing").hidden = groups.size > 0;
}

function refresh() {
  clearResult();
  const custom = mode === "custom";
  const zip = mode === "zip";
  pressed("tabs", "mode", mode);
  pressed("boards", "board", board);
  pressed("presets", "preset", preset);
  $("configure").hidden = zip;
  $("import").hidden = !zip;
  $("presets").hidden = custom;
  $("custom").hidden = $("save-fields").hidden = !custom;
  $("token").disabled = $("build").disabled = $("issue").disabled = preview || zip;
  $("build").textContent = custom && $("name").value ? "Сохранить и собрать" : "Собрать";
  $("teleperiod").disabled = $("name").disabled = !custom || zip;
  $("title").textContent = custom ? "Своя прошивка" : presets[preset].title;
  $("board-hint").textContent = board === "esp32" ? "Классический двухъядерный ESP32, Flash от 4 МБ" : "ESP8266, Flash от 1 МБ";
  $("mandatory").textContent = board === "esp32" ? "Для ESP32 также включены HTTPS-клиент, SPI, SD и Ping." : "";
  const keys = custom ? Array.from(selected) : presets[preset].features;
  const count = Object.values(features).filter(item => !item.board || item.board === board).length;
  $("count").textContent = `Выбрано ${selected.size} из ${count}`;
  $("extras").replaceChildren(...keys.map(key => element("span", features[key].label, "chip")));
  if (!keys.length) $("extras").append(element("span", "Только базовые функции", "sub"));
  for (const [flag, sources] of dependencyReasons(keys)) {
    const names = sources.map(key => features[key].label).join(", ");
    $("extras").append(element("small", `Добавим ${flag.slice(4)} для ${names}`));
  }
  $("copy").hidden = custom;
}

function show(text, kind = "") {
  $("result").hidden = false;
  $("status").textContent = text;
  $("status").dataset.kind = kind;
}

function download(text, name, bytes) {
  const link = element("a", text);
  link.href = URL.createObjectURL(new Blob([bytes], { type: "application/octet-stream" }));
  urls.push(link.href);
  link.download = name;
  $("downloads").append(link);
}

function ready(result) {
  kit = result;
  const { profile, usb, ota } = kit;
  const title = presets[profile.preset]?.title ?? "Своя прошивка";
  show(`${profile.board.toUpperCase()} · ${title}`, "ok");
  $("ready").hidden = false;
  $("info").textContent = `Tasmota ${profile.version} · USB · ${usb.name} · ${usb.data.length.toLocaleString("ru")} байт · SHA-256 проверена`;
  $("flags").textContent = profile.enable.join("\n");
  download(usb === ota ? "Скачать BIN для USB и OTA" : "Скачать OTA", ota.name, ota.data);
  if (usb !== ota) download("Скачать Factory для USB", usb.name, usb.data);
  download("Профиль JSON", "profile.json", JSON.stringify(profile, null, 2));
  $("warning").hidden = $("flash").hidden = $("setup").hidden = $("monitor-jump").hidden = !serial;
  $("support").textContent = serial
    ? "Подключите плату по USB. Сохраните резервную копию настроек. Полное стирание памяти отключено."
    : "Для прошивки откройте страницу в Chrome или Edge на компьютере с поддержкой Web Serial.";
}

function updateUsb() {
  const locked = busy || monitoring;
  $("confirm").disabled = $("private-fields").disabled = locked;
  $("flash").disabled = locked || !serial || !kit || !$("confirm").checked;
  if (!monitoring) $("monitor-connect").disabled = busy;
  $("monitor-jump").textContent = monitoring
    ? "Отключите серийный монитор, чтобы освободить порт ↑"
    : "Открыть серийный монитор ↑";
}

function setBusy(value) {
  busy = value;
  $("recent").disabled = value;
  $("controls").disabled = value;
  updateUsb();
  $("progress").hidden = !value;
}

function showRun(id) {
  $("run").href = `https://github.com/shaposhnikoff/tasmota-custom-builder/actions/runs/${id}`;
  $("run").hidden = false;
}

async function acquire(task, runId) {
  if (busy) return;
  clearResult();
  if (runId) showRun(runId);
  setBusy(true);
  $("progress").removeAttribute("value");
  show("Подготовка…");
  $("result").scrollIntoView({ block: "nearest" });
  try {
    ready(await task());
    $("result").scrollIntoView({ block: "nearest" });
  } catch (error) {
    show(error.message + ($("run").hidden ? "" : " Если архив готов, откройте его через «Из ZIP»."), "bad");
  } finally {
    setBusy(false);
  }
}

$("form").onsubmit = event => {
  event.preventDefault();
  if (preview || mode === "zip" || busy) return;
  const custom = mode === "custom";
  const token = $("token").value.trim();
  if (!token) {
    show("Введите токен GitHub или используйте кнопку «Через GitHub без токена».", "bad");
    $("token").focus();
    return;
  }
  $("token").value = "";
  const inputs = {
    board, preset: custom ? "custom" : preset,
    features: custom ? [...selected].sort().join(",") : "",
    save_as: custom ? $("name").value : "",
    teleperiod: custom ? $("teleperiod").value : "",
  };
  const repo = "https://github.com/shaposhnikoff/tasmota-custom-builder";
  let stop;
  let runId;
  acquire(() => buildFirmware(token, inputs, (id, message, attempt, run) => {
    runId = id;
    showRun(id);
    if (run?.status === "in_progress" && !stop) {
      stop = track($("progress"), $("elapsed"), run, board);
    }
    if (attempt) {
      stop?.();
      $("progress").value = 0.97;
    }
    if (inputs.save_as && attempt) {
      const name = inputs.save_as;
      $("saved").href = `${repo}/blob/profiles/${name}-${id}-${attempt}/profiles/${name}.json`;
      $("saved").hidden = false;
    }
    show(message);
  }).then(result => {
    watch?.(runId);
    return result;
  }).finally(() => stop?.()));
};

$("issue").onclick = () => {
  if (preview || busy || mode === "zip" || !$("form").reportValidity()) return;
  const custom = mode === "custom";
  const url = issueURL(board, custom ? "custom" : preset,
    custom ? [...selected].sort() : [], custom ? $("teleperiod").value : "",
    custom ? $("name").value : "");
  window.open(url.href, "_blank", "noopener,noreferrer");
  watch?.();
};

$("archive").onchange = () => {
  const file = $("archive").files[0];
  $("archive").value = "";
  if (file) acquire(async () => {
    if (file.size > maxArchive) throw new Error("Слишком большой архив");
    return openFirmware(new Uint8Array(await file.arrayBuffer()));
  });
};

function explain(error) {
  if (error.name === "NotFoundError") return "Порт не выбран. Выберите плату ещё раз.";
  if (error.name === "NetworkError") return "Проверьте кабель и закройте другие программы, использующие порт.";
  if (/connect|sync|timeout/i.test(error.message)) return "Зажмите BOOT, нажмите RESET, отпустите BOOT и повторите.";
  return error.message;
}

$("flash").onclick = async () => {
  if (busy || monitoring || !serial || !kit || !$("confirm").checked) return;
  const status = $("flash-status");
  setBusy(true);
  $("progress").value = 0;
  status.dataset.kind = "";
  status.textContent = "Выберите порт в окне браузера";
  try {
    const port = await navigator.serial.requestPort();
    await flash(port, kit.usb.data, kit.profile.board, {
      onStatus: text => { status.textContent = text; },
      onProgress: value => { $("progress").value = value; },
      onLog: text => { $("log").append(text); },
    });
    status.textContent = "Прошивка записана и проверена. Если плата не запустилась, нажмите RESET.";
    status.dataset.kind = "ok";
    $("setup").open = true;
  } catch (error) {
    status.textContent = explain(error);
    status.dataset.kind = "bad";
  } finally {
    $("confirm").checked = false;
    setBusy(false);
  }
};

$("tls").onchange = () => {
  if (["1883", "8883"].includes($("port").value)) $("port").value = $("tls").checked ? "8883" : "1883";
};

$("settings").onsubmit = async event => {
  event.preventDefault();
  if (busy || monitoring || !serial || !kit || $("setup").hidden) return;
  const status = $("setup-status");
  const settings = {
    ssid: $("ssid").value, wifiPassword: $("wifi-password").value,
    host: $("host").value.trim(), port: $("port").value, user: $("user").value,
    mqttPassword: $("mqtt-password").value, tls: $("tls").checked,
  };
  setBusy(true);
  status.dataset.kind = "";
  try {
    settingsFrame(settings);
    status.textContent = "Выберите ту же плату. Проверяю поддержку локальной настройки…";
    const port = await navigator.serial.requestPort();
    await provision(port, kit.profile.board, settings);
    status.textContent = "Плата приняла настройки. После перезапуска проверьте подключение.";
    status.dataset.kind = "ok";
    $("settings").reset();
  } catch (error) {
    status.textContent = explain(error);
    status.dataset.kind = "bad";
  } finally {
    $("wifi-password").value = $("mqtt-password").value = "";
    setBusy(false);
  }
};

$("confirm").onchange = updateUsb;
$("copy").onclick = () => {
  selected.clear();
  for (const key of presets[preset].features) selected.add(key);
  $("name").value = $("teleperiod").value = $("search").value = "";
  $("teleperiod").setCustomValidity("");
  mode = "custom";
  renderFeatures();
  refresh();
};
$("search").oninput = renderFeatures;
$("name").oninput = refresh;
$("teleperiod").oninput = () => {
  const value = Number($("teleperiod").value);
  $("teleperiod").setCustomValidity(value > 0 && value < 10 ? "Укажите 0 или от 10 до 3600" : "");
  refresh();
};
for (const button of document.querySelectorAll("[data-mode]")) {
  button.onclick = () => { mode = button.dataset.mode; refresh(); };
}
for (const button of document.querySelectorAll("[data-board]")) {
  button.onclick = () => {
    board = button.dataset.board;
    for (const key of selected) if (features[key].board && features[key].board !== board) selected.delete(key);
    renderFeatures();
    refresh();
  };
}
window.addEventListener("beforeunload", event => { if (busy) event.preventDefault(); });
$("preview").hidden = !preview;
setupMonitor(serial, active => {
  monitoring = active;
  if (active) $("confirm").checked = false;
  updateUsb();
});
makeCards();
renderFeatures();
refresh();
const watch = preview ? null : library(presets, acquire);
