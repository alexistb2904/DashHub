import assert from "node:assert/strict";
import { test } from "node:test";
import { refreshDashhub } from "../server/releases/dashhub.ts";

test("the download badge counts packages and ignores updater metadata", async (t) => {
	const asset = (name: string, download_count: number) => ({ name, download_count, browser_download_url: "", size: 1 });
	t.mock.method(globalThis, "fetch", async (url: string) =>
		Response.json(
			url.startsWith("https://api.github.com/")
				? [
						{
							tag_name: "v0.3.8",
							draft: false,
							prerelease: false,
							assets: [
								asset("latest.json", 10_000),
								asset("SHA256SUMS.txt", 100),
								asset("DashHub_0.3.8_x64-setup.exe.sig", 200),
								asset("DashHub_0.3.8_x64-setup.exe", 7),
								asset("DashHub-Companion.apk", 3),
							],
						},
					]
				: { breaks: [] }
		)
	);
	assert.equal((await refreshDashhub()).downloads, 10);
});

test("latest.json is downloaded again only when its upload changes", async (t) => {
	let updated_at = "2026-12-01T00:00:00Z";
	let body = '{"version":"0.5.5"}';
	let ok = true;
	let downloads = 0;
	const url = "https://github.com/alexistb2904/DashHub/releases/download/v0.5.5/latest.json";
	t.mock.method(globalThis, "fetch", async (to: string) => {
		if (to === url) {
			downloads++;
			return new Response(body, { status: ok ? 200 : 502 });
		}
		return Response.json(
			to.startsWith("https://api.github.com/")
				? [{ tag_name: "v0.5.5", draft: false, prerelease: false, assets: [{ name: "latest.json", browser_download_url: url, size: 1, download_count: 0, updated_at }] }]
				: { breaks: [] }
		);
	});
	const [first] = await Promise.all([refreshDashhub(), refreshDashhub()]);
	assert.equal(first.manifest?.body, body);
	await refreshDashhub();
	assert.equal(downloads, 1);

	const old = body;
	body = '{"version":"0.5.5","notes":"new"}';
	updated_at = "2026-12-02T00:00:00Z";
	ok = false;
	assert.equal((await refreshDashhub()).manifest?.body, old);
	ok = true;
	assert.equal((await refreshDashhub()).manifest?.body, body);
	assert.equal(downloads, 3);
});
