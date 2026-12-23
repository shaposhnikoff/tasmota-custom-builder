import { openFirmware, maxArchive } from "./firmware.js";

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

const actions = "https://api.github.com/repos/shaposhnikoff/tasmota-custom-builder/actions";

async function request(token, route, body) {
  const response = await fetch(`${actions}/${route}`, {
    headers: {
      Authorization: `Bearer ${token}`,
      Accept: "application/vnd.github+json",
      "X-GitHub-Api-Version": "2026-03-10",
      ...(body && { "Content-Type": "application/json" }),
    },
    ...(body && { method: "POST", body: JSON.stringify(body) }),
    cache: "no-store",
    referrerPolicy: "no-referrer",
  });
  if (!response.ok) throw new Error(`GitHub вернул HTTP ${response.status}. Проверьте права Actions.`);
  return response;
}

async function download(token, run, inputs) {
  const list = await request(token, `runs/${run.id}/artifacts`);
  const { artifacts } = await list.json();
  const name = `firmware-${run.id}-${run.run_attempt}`;
  const artifact = artifacts.find(a => a.name === name && !a.expired);
  if (!artifact?.digest || !Number.isSafeInteger(artifact.id) || artifact.size_in_bytes > maxArchive) {
    throw new Error("Проверенный архив недоступен");
  }
  const response = await request(token, `artifacts/${artifact.id}/zip`);
  return openFirmware(new Uint8Array(await response.arrayBuffer()), inputs, artifact.digest);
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
      return download(token, run, inputs);
    }
    update(id, run.status === "in_progress" ? "Идёт сборка" : "Сборка в очереди");
    await new Promise(resolve => setTimeout(resolve, 10000));
  }
  throw new Error("Проверьте результат на GitHub и откройте ZIP вручную");
}
