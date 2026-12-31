import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

const read = (path: string) => readFileSync(new URL(`../${path}`, import.meta.url), "utf8");

test("every path of the public API description is a route of the site", () => {
	const paths = Object.keys(JSON.parse(read("public/openapi.json")).paths);
	const routes = read("app/routes.ts");
	assert.ok(paths.length);
	assert.deepEqual(
		paths.filter((path) => !routes.includes(`route("${path.slice(1).replace(/\{(\w+)\}/g, ":$1")}",`)),
		[]
	);
});
