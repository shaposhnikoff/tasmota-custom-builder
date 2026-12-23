import dependencies from "./dependencies.json" with { type: "json" };

/** Group each automatic flag by the explicit selections that still need it. */
export function dependencyReasons(keys) {
  const reasons = new Map();
  for (const key of keys) {
    for (const flag of dependencies[key] ?? []) {
      if (keys.includes(flag)) continue;
      if (!reasons.has(flag)) reasons.set(flag, []);
      reasons.get(flag).push(key);
    }
  }
  return reasons;
}
