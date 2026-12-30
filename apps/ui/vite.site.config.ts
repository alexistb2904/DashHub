import preact from "@preact/preset-vite";
import { readFile } from "node:fs/promises";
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
		// The pictures of the sample data are written inside its files. The site serves them as files, so a visitor only loads those on screen.
		{
			name: "sample-pictures",
			apply: "build",
			enforce: "pre",
			async load(id) {
				if (!/\/demo\/shots\/[^/]+\.json$/.test(id)) return null;
				return (await readFile(id, "utf8")).replace(/data:image\/(webp|png|jpeg);base64,([\w+/=]+)/g, (_, type, data) => {
					const file = this.emitFile({ type: "asset", name: `sample.${type}`, source: Buffer.from(data, "base64") });
					return `sample-picture:${file}:`;
				});
			},
			renderChunk(code) {
				return code.includes("sample-picture:") ? { code: code.replace(/sample-picture:([\w$-]+):/g, (_, file) => `/${this.getFileName(file)}`), map: null } : null;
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
