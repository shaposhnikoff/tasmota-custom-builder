import { openFirmware, maxArchive } from "./firmware.js";

export const repo = "shaposhnikoff/tasmota-custom-builder";
export const actions = `https://api.github.com/repos/${repo}/actions`;
const owner = repo.split("/")[0];
const positive = n => Number.isSafeInteger(n) && n > 0;

export function ownerRuns(runs) {
  return runs.filter(run =>
    run.actor?.login === owner && run.triggering_actor?.login === owner &&
    run.head_repository?.full_name === repo && run.head_branch === "main" &&
    positive(run.id) && positive(run.run_attempt) && run.conclusion !== "skipped" &&
    ((run.path === ".github/workflows/build.yml" && run.event === "workflow_dispatch") ||
     (run.path === ".github/workflows/firmware-profile.yml" && run.event === "issues")));
}

export function currentRuns(runs, published, now = Date.now()) {
  return runs.filter(run =>
    !published.some(item => item.id === run.id && item.attempt === run.run_attempt) &&
    (run.status !== "completed" || now - Date.parse(run.updated_at) < 10 * 60 * 1000));
}

export function estimate(elapsed, seconds) {
  return Math.max(2, Math.min(92, Math.floor(90 * elapsed / seconds)));
}

export function validEntry(entry) {
  return positive(entry?.id) && positive(entry.attempt) &&
    ["esp8266", "esp32"].includes(entry.board) && typeof entry.preset === "string" &&
    /^sha256:[0-9a-f]{64}$/.test(entry.digest);
}

export async function publishedBuilds() {
  const response = await fetch(`./firmware/index.json?t=${Math.floor(Date.now()/10000)}`,
    { cache: "no-store", credentials: "omit" });
  if (!response.ok) throw new Error("Каталог прошивок временно недоступен");
  const entries = await response.json();
  if (!Array.isArray(entries) || !entries.every(validEntry)) throw new Error("Ошибка каталога прошивок");
  return entries.slice(0, 10);
}

export async function loadPublished(entry, inputs = entry) {
  if (!validEntry(entry)) throw new Error("Неверные данные сборки");
  const response = await fetch(`./firmware/${entry.id}-${entry.attempt}.zip`, { credentials: "omit" });
  if (!response.ok || Number(response.headers.get("Content-Length")) > maxArchive) {
    throw new Error("Архив недоступен. Обновите список сборок.");
  }
  return openFirmware(new Uint8Array(await response.arrayBuffer()), inputs, entry.digest);
}
