import { execSync } from "node:child_process";
import { cpSync, rmSync } from "node:fs";

const site = new URL("../demo/dist/", import.meta.url);
const out = new URL("../public/demo/", import.meta.url);
const assets = new URL("../public/assets/", import.meta.url);
// The extension list comes from the real server, like in the Docker build. Without Python, the committed copy stays.
try {
	execSync("python apps/website/demo/capture/gen-manifest.py", { cwd: new URL("../../../", import.meta.url), stdio: "inherit" });
} catch {
	console.warn("Could not refresh apps/website/demo/capture/manifest.en.json, the demo uses the committed copy.");
}
execSync("pnpm site", { cwd: new URL("../../ui/", import.meta.url), stdio: "inherit" });
for (const old of [out, assets]) rmSync(old, { recursive: true, force: true });
cpSync(new URL("assets", site), assets, { recursive: true });
for (const item of ["hub.html", "editor.html", "widget.html"]) cpSync(new URL(item, site), new URL(item, out), { recursive: true });
