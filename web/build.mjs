// Bundles the constructor page into dist/web.
import { cpSync, mkdirSync, rmSync } from "node:fs";
import { join, resolve } from "node:path";
import { build } from "esbuild";

const root = resolve(import.meta.dirname, "..");
const out = join(root, "dist", "web");

rmSync(out, { recursive: true, force: true });
mkdirSync(out, { recursive: true });
await build({
  entryPoints: [join(import.meta.dirname, "app.js")],
  bundle: true,
  minify: true,
  format: "esm",
  target: "es2022",
  outdir: out,
});
cpSync(join(import.meta.dirname, "index.html"), join(out, "index.html"));
cpSync(join(import.meta.dirname, "style.css"), join(out, "style.css"));
console.log(`Site ready: ${out}`);
