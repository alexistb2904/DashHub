import assert from "node:assert/strict";
import { existsSync, globSync, readFileSync } from "node:fs";
import { test } from "node:test";

const site = new URL("../", import.meta.url);
const root = new URL("../../", site);
const LINK = /(?:github\.com\/alexistb2904\/DashHub\/(?:blob|tree|commits)|raw\.githubusercontent\.com\/(?:alexistb2904\/DashHub|\$\{env\.dashhubRepo\}))\/main\/([\w./-]+)/g;

test("every link to a file of the repository leads to one", () => {
	const links = globSync(["app/**/*.{ts,tsx,json}", "server/**/*.{ts,json,md}"], { cwd: site }).flatMap((file) =>
		[...readFileSync(new URL(file, site), "utf8").matchAll(LINK)].map(([, path]) => [file, path.replace(/\.$/, "")])
	);
	assert.ok(links.length > 100);
	assert.deepEqual(
		links.filter(([, path]) => !existsSync(new URL(path, root))),
		[]
	);
});
