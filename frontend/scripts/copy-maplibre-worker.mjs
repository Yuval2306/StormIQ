// MapLibre 6 runs its tile parsing in a module worker that bundlers can't always resolve.
// Serve the worker (and the chunk it imports) from /public, matching the installed version.
import { copyFileSync, mkdirSync } from "node:fs";
import { createRequire } from "node:module";
import { dirname, join } from "node:path";

const dist = join(dirname(createRequire(import.meta.url).resolve("maplibre-gl/package.json")), "dist");
mkdirSync("public/maplibre", { recursive: true });
for (const f of ["maplibre-gl-worker.mjs", "maplibre-gl-shared.mjs"]) copyFileSync(join(dist, f), join("public/maplibre", f));
console.log("maplibre worker copied to public/maplibre");
