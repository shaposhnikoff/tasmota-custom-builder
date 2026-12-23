import { currentRuns, estimate, loadPublished, publishedBuilds, repo } from "./builds.js";
import { recentRuns } from "./github.js";

const $ = id => document.getElementById(id);
let entries = [];
let runs = [];
let monitoringUntil = 0;
let pausedUntil = 0;
let refreshTimer;
let loading = false;

function node(tag, text, className = "") {
  const el = document.createElement(tag);
  el.className = className;
  el.textContent = text;
  return el;
}

function toggle(open) {
  $("recent").hidden = !open;
  $("expand").setAttribute("aria-expanded", String(open));
}

function jobLink(id) {
  const a = node("a", "Журнал ↗");
  a.href = `https://github.com/${repo}/actions/runs/${id}`;
  a.target = "_blank";
  a.rel = "noopener";
  return a;
}

function clock(seconds) {
  return Math.floor(seconds/60) + ":" + String(seconds%60).padStart(2, "0");
}

export function track(bar, label, run, board) {
  let started = Date.parse(run?.run_started_at);
  if (!Number.isFinite(started)) started = Date.now();
  const times = entries.filter(item => item.board === board && item.seconds > 0).map(item => item.seconds);
  const average = times.length ? times.reduce((a,b) => a+b, 0) / times.length : board === "esp8266" ? 120 : 240;
  const tick = () => {
    const seconds = Math.max(0, Math.floor((Date.now() - started)/1000));
    bar.value = estimate(seconds, average) / 100;
    label.textContent = `${clock(seconds)} · ориентировочно ${clock(Math.round(average))}`;
  };
  label.hidden = false;
  tick();
  const interval = setInterval(tick, 1000);
  return () => { clearInterval(interval); label.hidden = true; };
}

function renderReady(presets, acquire) {
  $("expand").textContent = `Готовые сборки · ${entries.length}`;
  const rows = entries.map(item => {
    const row = node("div", "", "build-row");
    const title = presets[item.preset]?.title ?? "Своя прошивка";
    const info = node("div", `${item.board.toUpperCase()} · ${title}`);
    const date = new Date(item.completed).toLocaleString("ru", { dateStyle:"short", timeStyle:"short" });
    const source = (item.issue ? `Issue #${item.issue}` : `#${item.id}`) +
      (item.attempt > 1 ? ` · попытка ${item.attempt}` : "");
    info.append(node("small", `${date} · ${source} · ${Math.ceil(item.size/1024)} КБ`));
    const button = node("button", "Выбрать", "choose");
    button.type = "button";
    button.onclick = () => acquire(() => loadPublished(item), item.id);
    row.append(info, button);
    return row;
  });
  if (!rows.length) rows.push(node("p","Здесь появятся последние 10 опубликованных прошивок.", "sub"));
  $("recent").replaceChildren(...rows);
}

let stopClocks = [];
function renderActive(current) {
  stopClocks.forEach(stop => stop());
  stopClocks = [];
  const rows = current.map(run => {
    const row = node("div", "", "activity");
    const line = node("div", "", "line");
    const finished = run.status === "completed";
    const failed = finished && run.conclusion !== "success";
    const running = run.status === "in_progress";
    const state = failed ? (run.conclusion === "cancelled" ? "Отменена" : "Ошибка сборки") :
      finished ? "Публикация" : running ? "Идёт сборка" : "В очереди";
    const title = run.display_title.replace(/^(Firmware|Tasmota) · /, "");
    line.append(node("strong", `${title} · ${state}`), jobLink(run.id));
    row.append(line);
    if (failed) {
      row.dataset.kind = "bad";
    } else {
      const bar = document.createElement("progress");
      bar.setAttribute("aria-label", state);
      row.append(bar);
      if (running) {
        const label = node("small","");
        row.append(label);
        const board = title.toLowerCase().includes("esp8266") ? "esp8266" : "esp32";
        stopClocks.push(track(bar, label, run, board));
      }
      if (finished) bar.value = 0.97;
    }
    return row;
  });
  $("active").replaceChildren(...rows);
}

/** Poll only around real activity. Public GitHub API requests share an IP quota. */
export function library(presets, acquire) {
  $("library").hidden = false;
  $("expand").onclick = () => toggle($("recent").hidden);
  $("reload").onclick = () => refresh();
  let timerDue = 0;
  let initialized = false;
  let expectedId;

  async function refresh() {
    if (loading || document.hidden) return;
    clearTimeout(refreshTimer);
    loading = $("reload").disabled = true;
    const previous = entries;
    let note = "";
    const check = Date.now() >= pausedUntil && Date.now() >= timerDue;
    const [index, status] = await Promise.allSettled([publishedBuilds(), check ? recentRuns() : runs]);
    if (index.status === "fulfilled") {
      entries = index.value;
      renderReady(presets, acquire);
    } else {
      note = "Не удалось обновить каталог. Попробуйте ещё раз или откройте ZIP.";
    }
    if (status.status === "fulfilled") {
      runs = status.value;
      if (check) timerDue = Date.now() + 12000;
    } else {
      pausedUntil = Date.now() + (status.reason.limited ? 5 * 60000 : 30000);
    }
    const current = currentRuns(runs, entries);
    renderActive(current);
    const added = entries.some(entry => !previous.some(old => old.id === entry.id && old.attempt === entry.attempt));
    const matched = !expectedId || entries.some(entry => entry.id === expectedId);
    if (initialized && added && matched) {
      toggle(true);
      monitoringUntil = 0;
      expectedId = undefined;
      note = "Новая прошивка готова. Выберите её в списке.";
    }
    initialized = true;
    if (expectedId && matched) monitoringUntil = 0;
    const waiting = Date.now() < monitoringUntil;
    if (waiting && !current.length && !note) note = expectedId ? "Ожидаю публикацию на сайте…" : "Ожидаю новую сборку на GitHub…";
    if (Date.now() < pausedUntil && !note) note = "GitHub временно не отдаёт статусы. Проверяю каталог.";
    $("feed-note").textContent = note;
    loading = $("reload").disabled = false;
    if (waiting || current.some(run => run.status !== "completed" || run.conclusion === "success")) {
      refreshTimer = setTimeout(refresh, 15000);
    }
  }

  document.addEventListener("visibilitychange", () => { if (!document.hidden) refresh(); });
  refresh();
  return (id) => {
    expectedId = id;
    monitoringUntil = Date.now() + 12 * 60000;
    if (!id) {
      toggle(true);
      $("library").scrollIntoView({block:"nearest"});
    }
    refresh();
  };
}
