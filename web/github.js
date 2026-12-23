import { openFirmware, maxArchive } from "./firmware.js";
import { actions, loadPublished, ownerRuns, publishedBuilds } from "./builds.js";

/** Hand off a token-free request to the owner's own GitHub session. */
export function issueURL(board, preset, features, period, name) {
  const url = new URL("https://github.com/shaposhnikoff/tasmota-custom-builder/issues/new");
  const fields = { Preset: preset, Enable: features.join(","), TelePeriod: period };
  const body = Object.entries(fields)
    .map(([key, value]) => `### ${key}\n\n${value || "_No response_"}`).join("\n\n");
  url.searchParams.set("title", `[firmware:${board}] ${name || preset}`);
  url.searchParams.set("body", body);
  return url;
}

async function request(token, route, body) {
  const response = await fetch(`${actions}/${route}`, {
    headers: {
      ...(token && { Authorization: `Bearer ${token}` }),
      Accept: "application/vnd.github+json",
      "X-GitHub-Api-Version": "2026-03-10",
      ...(body && { "Content-Type": "application/json" }),
    },
    ...(body && { method: "POST", body: JSON.stringify(body) }),
    cache: "no-store",
    referrerPolicy: "no-referrer",
  });
  if (!response.ok) {
    const error = new Error(`GitHub вернул HTTP ${response.status}` + (token ? ". Проверьте права Actions." : ""));
    error.limited = [403, 429].includes(response.status);
    throw error;
  }
  return response;
}

export async function recentRuns(token) {
  const query = token ? "status=success&per_page=100" : "per_page=20";
  const response = await request(token, `runs?branch=main&${query}`);
  return ownerRuns((await response.json()).workflow_runs);
}

export async function archive(token, run) {
  const list = await request(token, `runs/${run.id}/artifacts`);
  const { artifacts } = await list.json();
  const name = `firmware-${run.id}-${run.run_attempt}`;
  const artifact = artifacts.find(a => a.name === name && !a.expired);
  if (!artifact) return null;
  if (!/^sha256:[0-9a-f]{64}$/.test(artifact.digest) || !Number.isSafeInteger(artifact.id) || artifact.size_in_bytes > maxArchive) {
    throw new Error("Проверенный архив недоступен");
  }
  const response = await request(token, `artifacts/${artifact.id}/zip`);
  return { bytes: new Uint8Array(await response.arrayBuffer()), digest: artifact.digest };
}

async function download(token, run, inputs, update) {
  let zip;
  try {
    zip = await archive(token, run);
  } catch (error) {
    // Some browsers block the cross-origin redirect to Actions storage.
    if (!(error instanceof TypeError)) throw error;
  }
  if (zip) return openFirmware(zip.bytes, inputs, zip.digest);
  update(run.id, "Сборка готова · жду публикации на сайте", run.run_attempt);
  for (let i = 0; i < 18; i++) {
    const entries = await publishedBuilds().catch(() => []);
    const match = entries.find(entry => entry.id === run.id && entry.attempt === run.run_attempt);
    if (match) return loadPublished(match, inputs);
    await new Promise(resolve => setTimeout(resolve, 10000));
  }
  throw new Error("Архив ещё не появился на сайте");
}

export async function buildFirmware(token, inputs, update) {
  const response = await request(token, "workflows/build.yml/dispatches", { ref: "main", inputs });
  const { workflow_run_id: id } = await response.json();
  if (!Number.isSafeInteger(id)) throw new Error("GitHub не вернул номер запуска");
  const deadline = Date.now() + 42 * 60 * 1000;
  update(id, "Ожидаю запуска");
  while (Date.now() < deadline) {
    const run = await (await request(token, `runs/${id}`)).json();
    if (run.id !== id) throw new Error("Номер запуска не совпадает");
    if (run.status === "completed") {
      if (run.conclusion !== "success") throw new Error(`Статус сборки · ${run.conclusion}`);
      update(id, "Проверяю архив и контрольные суммы", run.run_attempt);
      return download(token, run, inputs, update);
    }
    update(id, run.status === "in_progress" ? "Идёт сборка" : "Сборка в очереди", null, run);
    await new Promise(resolve => setTimeout(resolve, 10000));
  }
  throw new Error("Проверьте результат на GitHub и откройте ZIP вручную");
}
