// The widget debug harness, for development only: `pnpm debug`, then http://localhost:5199/. Never built or shipped.
import { execFileSync } from "node:child_process";
import { existsSync, mkdirSync, readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { defineConfig, type PluginOption } from "vite";
import base from "./vite.config";

const repo = resolve(import.meta.dirname, "../..");
const venv = resolve(repo, "apps/server/.venv", process.platform === "win32" ? "Scripts/python.exe" : "bin/python");
const python = existsSync(venv) ? venv : "python";
const out = resolve(import.meta.dirname, "node_modules/.dashhub-debug/manifest.json");
const PICTURE = `<svg xmlns="http://www.w3.org/2000/svg" width="148" height="148" viewBox="0 0 120 120"><defs><linearGradient id="g" x2="1" y2="1"><stop offset="0" stop-color="#6d1f4e"/><stop offset="1" stop-color="#e0904f"/></linearGradient></defs><rect width="120" height="120" fill="url(#g)"/><circle cx="60" cy="52" r="22" fill="#ffd9a0"/></svg>`;

export default defineConfig({
  ...base,
  root: resolve(import.meta.dirname, "debug"),
  build: {},
  server: { port: 5199, fs: { allow: [repo] } },
  plugins: [
    ...(base.plugins as PluginOption[]),
    {
      name: "dashhub-debug-server",
      configureServer(server) {
        mkdirSync(dirname(out), { recursive: true });
        server.middlewares.use((req, res, next) => {
          const path = (req.url ?? "").split("?")[0];
          if (path === "/api/manifest") {
            execFileSync(python, [resolve(repo, "apps/website/demo/capture/gen-manifest.py"), out], { stdio: "ignore" });
            res.setHeader("Content-Type", "application/json");
            return res.end(readFileSync(out));
          }
          const ext = path.match(/^\/ext\/([\w-]+)\/([\w.-]+)$/);
          if (ext && existsSync(resolve(repo, "plugins", ext[1], ext[2]))) {
            res.setHeader("Content-Type", ext[2].endsWith(".css") ? "text/css" : "text/javascript");
            return res.end(readFileSync(resolve(repo, "plugins", ext[1], ext[2])));
          }
          if (/^\/(p|photos|icons|__avatar)\//.test(path)) {
            res.setHeader("Content-Type", "image/svg+xml");
            return res.end(PICTURE);
          }
          next();
        });
      },
    },
  ],
});
