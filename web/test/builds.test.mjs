import { test } from "node:test";
import assert from "node:assert/strict";
import { ownerRuns, currentRuns, estimate, loadPublished } from "../builds.js";

const repo = "shaposhnikoff/tasmota-custom-builder";
const now = Date.parse("2026-12-23T12:00:00Z");
const run = {
  id: 70, run_attempt: 2, status: "in_progress", conclusion: null,
  actor: {login:"shaposhnikoff"}, triggering_actor:{login:"shaposhnikoff"},
  head_branch:"main", head_repository:{full_name:repo}, event:"issues",
  path:".github/workflows/firmware-profile.yml", display_title:"Firmware · Issue #5 · esp8266",
  run_started_at:"2026-12-23T11:59:00Z", updated_at:"2026-12-23T11:59:00Z",
};

test("only the owner's two firmware workflows on main are eligible", () => {
  const bad = [{actor:{login:"other"}}, {triggering_actor:{login:"other"}}, {head_branch:"work"},
    {head_repository:{full_name:"other/repo"}}, {event:"pull_request"}, {path:".github/workflows/pages.yml"},
    {conclusion:"skipped"}, {id:"bad"}, {run_attempt:0}];
  const manual = {...run, event:"workflow_dispatch", path:".github/workflows/build.yml", id:71};
  assert.deepEqual(ownerRuns([run, ...bad.map(change=>({...run,...change})), manual]), [run, manual]);
});

test("a previous attempt cannot stand in for the current ZIP", () => {
  const complete = {...run, status:"completed", conclusion:"success"};
  const entry = {id:70, attempt:1};
  assert.equal(currentRuns([complete], [entry], now).length, 1);
  assert.equal(currentRuns([complete], [{...entry, attempt:2}], now).length, 0);
  assert.equal(currentRuns([complete], [], now+3600000).length, 0);
  assert.equal(currentRuns([run], [], now).length, 1);
  assert.equal(currentRuns([run], [{...entry, attempt:2}], now).length, 0);
  const failed = {...complete, conclusion:"failure"};
  assert.deepEqual(currentRuns([failed], [], now), [failed]);
});

test("elapsed time is only an estimate and never signals completion", () => {
  assert.ok(estimate(30, 120) < estimate(90,120));
  assert.ok(estimate(600,120) < 100);
  assert.ok(estimate(-10,120) >= 0);
});

test("invalid identifiers and missing digests cannot initiate a download", async t => {
  t.mock.method(globalThis, "fetch", async () => assert.fail("unexpected request"));
  for (const entry of [{id:"../",attempt:1},{id:70,attempt:1},{id:70,attempt:0}]) {
    await assert.rejects(loadPublished(entry), /сборк/i);
  }
  assert.equal(fetch.mock.callCount(),0);
});
