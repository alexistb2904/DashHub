import assert from "node:assert/strict";
import { test } from "node:test";
import { resolve } from "node:path";
import { preprocessCSS, resolveConfig } from "vite";

test("the fallback of a shorthand keeps the longhands written after it", async () => {
	const web = resolve(import.meta.dirname, "../..");
	const config = await resolveConfig({ root: web, configFile: resolve(web, "vite.config.ts"), logLevel: "silent" }, "build");
	const { code } = await preprocessCSS(
		".w { background-size: 1px; background: linear-gradient(color-mix(in srgb, var(--a) 36%, transparent), red); -webkit-background-clip: text; background-clip: text; color: red }",
		resolve(web, "x.css"),
		config
	);
	const fallback = code.slice(code.indexOf("@supports"));
	assert.match(fallback, /background: linear-gradient\([^;]*;\s*-webkit-background-clip: text;\s*background-clip: text/);
	assert.doesNotMatch(fallback, /background-size|[^-]color: red;/);
});
