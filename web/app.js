import { unzipSync } from "fflate";
import { flash } from "./flash.js";

const OWNER = "shaposhnikoff";
const REPO = "tasmota-custom-builder";
const WORKFLOW = "build.yml";
const API = "https://api.github.com";

const $ = (id) => document.getElementById(id);
const form = $("form");
const buildBtn = $("build");
const flashBtn = $("flash");
const status = $("status");
const flashStatus = $("flash-status");
const progress = $("progress");
const log = $("log");

let firmware = null;
let firmwareChip = "esp32";

function show(text, kind = "") {
  status.textContent = text;
  status.dataset.kind = kind;
}

function flashShow(text, kind = "") {
  flashStatus.textContent = text;
  flashStatus.dataset.kind = kind;
}

function logLine(text) {
  log.append(`${text}\n`);
  log.scrollTop = log.scrollHeight;
}

async function api(path, method, token, body) {
  const response = await fetch(`${API}${path}`, {
    method,
    headers: {
      Authorization: `Bearer ${token}`,
      Accept: "application/vnd.github+json",
      "X-GitHub-Api-Version": "2022-11-28",
      ...(body ? { "Content-Type": "application/json" } : {}),
    },
    ...(body ? { body: JSON.stringify(body) } : {}),
  });
  if (!response.ok) {
    const text = await response.text();
    throw new Error(`GitHub API ${response.status}: ${text.slice(0, 200)}`);
  }
  if (response.status === 204) return null;
  return response.json();
}

async function waitForRun(token, startedAt) {
  // Poll for the newest workflow_dispatch run created after our trigger.
  for (let i = 0; i < 60; i++) {
    const data = await api(
      `/repos/${OWNER}/${REPO}/actions/workflows/${WORKFLOW}/runs?event=workflow_dispatch&per_page=5`,
      "GET", token,
    );
    const run = data.workflow_runs.find((r) => new Date(r.created_at) >= startedAt);
    if (run && ["completed", "failure", "cancelled"].includes(run.status)) {
      if (run.conclusion !== "success") {
        throw new Error(`Сборка завершилась: ${run.conclusion}. Откройте журнал GitHub.`);
      }
      return run;
    }
    if (run) {
      show(`Сборка: ${run.status}…`, "ok");
    }
    await new Promise((resolve) => setTimeout(resolve, 15000));
  }
  throw new Error("Не дождались завершения сборки (таймаут)");
}

async function downloadArtifact(run, token) {
  const data = await api(`/repos/${OWNER}/${REPO}/actions/runs/${run.id}/artifacts`, "GET", token);
  const artifact = data.artifacts.find((a) => !a.expired);
  if (!artifact) throw new Error("Артефакт не найден");
  const response = await fetch(`${API}/repos/${OWNER}/${REPO}/actions/artifacts/${artifact.id}/zip`, {
    headers: { Authorization: `Bearer ${token}`, Accept: "application/vnd.github+json" },
  });
  if (!response.ok) throw new Error(`Скачивание артефакта: HTTP ${response.status}`);
  const zip = new Uint8Array(await response.arrayBuffer());
  const files = unzipSync(zip);
  const name = Object.keys(files).find((n) => n.endsWith(".bin"));
  if (!name) throw new Error(".bin не найден в артефакте");
  return files[name];
}

async function runBuild(event) {
  event.preventDefault();
  const board = $("board").value;
  const mqttTls = $("mqtt_tls").checked;
  const berry = $("berry").checked;
  const token = $("token").value.trim();
  if (!token) {
    show("Введите персональный токен GitHub", "bad");
    return;
  }
  localStorage.setItem("github-token", token);

  firmwareChip = board;

  log.textContent = "";
  progress.hidden = false;
  progress.value = 0;
  buildBtn.disabled = true;
  flashBtn.disabled = true;
  $("flash-section").hidden = true;

  try {
    show("Запускаю сборку…");
    await api(`/repos/${OWNER}/${REPO}/actions/workflows/${WORKFLOW}/dispatches`, "POST", token, {
      ref: "main",
      inputs: { board, mqtt_tls: String(mqttTls), berry: String(berry) },
    });
    logLine("Сборка запущена в GitHub Actions");

    const startedAt = new Date(Date.now() - 1000);
    const run = await waitForRun(token, startedAt);
    show("Сборка завершена. Скачиваю прошивку…", "ok");

    firmware = await downloadArtifact(run, token);
    logLine(`Скачано: прошивка (${firmware.length} байт)`);

    progress.value = 1;
    show("Готово. Подключите устройство и нажмите «Подключить и прошить»", "ok");
    $("flash-section").hidden = false;
    flashBtn.disabled = false;
  } catch (error) {
    console.error(error);
    logLine(error.message);
    show(`Ошибка: ${error.message}`, "bad");
  } finally {
    buildBtn.disabled = false;
  }
}

async function runFlash() {
  if (!firmware) return;
  flashBtn.disabled = true;
  try {
    flashShow("Выберите порт устройства в окне браузера");
    const port = await navigator.serial.requestPort();
    await flash(port, firmware, firmwareChip, {
      onStatus: (text) => flashShow(text),
      onProgress: (value) => {
        progress.hidden = false;
        progress.value = value;
      },
      onLog: (text) => logLine(text),
    });
    flashShow("Готово. Перезагрузите устройство", "ok");
  } catch (error) {
    console.error(error);
    flashShow(`Ошибка прошивки: ${error.cause?.message ?? error.message}`, "bad");
  } finally {
    flashBtn.disabled = false;
  }
}

$("token").value = localStorage.getItem("github-token") ?? "";
form.addEventListener("submit", runBuild);
flashBtn.addEventListener("click", runFlash);

if (!("serial" in navigator)) {
  show("Этот браузер не умеет работать с USB. Откройте страницу в Chrome или Edge", "bad");
}
