import assert from "node:assert/strict";
import { test } from "node:test";
import { refreshDashhub } from "./dashhub.ts";

test("the download badge counts packages and ignores updater metadata", async (t) => {
	const asset = (name: string, download_count: number) => ({ name, download_count, browser_download_url: "", size: 1 });
	t.mock.method(globalThis, "fetch", async (url: string) => Response.json(url.startsWith("https://api.github.com/") ? [
		{ tag_name: "v0.3.8", draft: false, prerelease: false, assets: [
			asset("latest.json", 10_000),
			asset("SHA256SUMS.txt", 100),
			asset("DashHub_0.3.8_x64-setup.exe.sig", 200),
			asset("DashHub_0.3.8_x64-setup.exe", 7),
			asset("DashHub-Companion.apk", 3),
		] },
	] : { breaks: [] }));
	assert.equal((await refreshDashhub()).downloads, 10);
});
