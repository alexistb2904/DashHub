import preact from "@preact/preset-vite";
import { resolve } from "node:path";
import { defineConfig } from "vite";
import app from "./vite.config";

const site = resolve(import.meta.dirname, "../website/demo");

export default defineConfig({
	root: site,
	base: "/",
	plugins: [
		preact(),
		// apps/website/demo sits outside apps/ui, so its bare preact imports are resolved as if they came from there.
		{
			name: "web-deps",
			enforce: "pre",
			resolveId(id, importer, opts) {
				if (!/^preact(\/|$)/.test(id) || importer?.startsWith(import.meta.dirname)) return null;
				return this.resolve(id, resolve(import.meta.dirname, "index.html"), { ...opts, skipSelf: true });
			},
		},
		// ?url alone copies widget.js without the files it imports.
		{
			name: "extension-scripts",
			apply: "build",
			enforce: "pre",
			load(id) {
				if (!/\/plugins\/[^/]+\/widget\.js\?url$/.test(id)) return null;
				return `export default import.meta.ROLLUP_FILE_URL_${this.emitFile({ type: "chunk", id: id.slice(0, -4) })}`;
			},
		},
	],
	css: app.css,
	build: {
		target: app.build!.target,
		outDir: resolve(site, "dist"),
		emptyOutDir: true,
		rollupOptions: { input: { editor: resolve(site, "editor.html"), hub: resolve(site, "hub.html"), widget: resolve(site, "widget.html") } },
	},
	server: { fs: { allow: [resolve(import.meta.dirname, "../..")] } },
});
