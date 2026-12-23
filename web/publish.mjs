// Runs only in the Pages build job. Never extract files to the Pages root.
import { mkdir, writeFile } from "node:fs/promises";
import { join } from "node:path";
import { pathToFileURL } from "node:url";
import { unzipSync } from "fflate";
import { recentRuns, archive } from "./github.js";
import { openFirmware } from "./firmware.js";

export async function* confirmedBuilds(token) {
  if (!token) throw new Error("Missing Actions read permission");
  const runs = (await recentRuns(token)).filter(run => run.conclusion === "success");
  runs.sort((a, b) => Date.parse(b.updated_at) - Date.parse(a.updated_at));
  let count = 0;
  for (const run of runs) {
    const zip = await archive(token, run);
    if (!zip) continue;
    const { profile, usb, ota } = await openFirmware(zip.bytes, null, zip.digest);
    const allowed = new Set(["profile.json", "user_config_override.h", "SHA256SUMS", usb.name, ota.name]);
    unzipSync(zip.bytes, { filter({ name }) {
      if (!allowed.delete(name)) throw new Error("Unexpected file in firmware artifact");
      return false;
    } });
    const { id, run_attempt: attempt, updated_at: completed } = run;
    const seconds = Math.round((Date.parse(completed) - Date.parse(run.run_started_at)) / 1000);
    const issue = run.display_title.match(/Issue #(\d+)/)?.[1];
    const entry = { id, attempt, completed, seconds, issue, digest: zip.digest, board: profile.board,
      preset: profile.preset, size: usb.data.length, version: profile.version };
    yield { entry, bytes: zip.bytes };
    if (++count === 10) break;
  }
}

async function publish(directory, token) {
  const entries = [];
  await mkdir(directory, { recursive: true });
  for await (const { entry, bytes } of confirmedBuilds(token)) {
    entries.push(entry);
    await writeFile(join(directory, `${entry.id}-${entry.attempt}.zip`), bytes);
  }
  await writeFile(join(directory, "index.json"), JSON.stringify(entries));
  console.log(`Verified and indexed ${entries.length} firmware archives`);
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  await publish("../dist/web/firmware", process.env.GH_TOKEN);
}
