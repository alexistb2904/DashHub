import assert from "node:assert/strict";
import { test } from "node:test";
import { androidDownload } from "../server/releases/android-download.ts";

const asset = (name: string, size = 1_200_000) => ({
	name,
	size,
	url: `https://github.com/alexistb2904/DashHub/releases/download/v0.3.8/${name}`,
});

test("accepts a published companion APK with or without a version suffix", () => {
	for (const name of ["DashHub-Companion.apk", "DashHub-Companion-0.2.3.apk", "DashHub_Companion_0.2.3_release.apk", "DashHub-Companion-release.apk"]) {
		const apk = asset(name);
		assert.equal(androidDownload([asset("DashHub_0.3.8_x64-setup.exe"), apk]), apk);
	}
});

test("does not offer debug, unsigned, beta, empty or unrelated assets", () => {
	assert.equal(
		androidDownload([
			asset("DashHub-Companion-0.2.3-debug.apk"),
			asset("DashHub-Companion-release-unsigned.apk"),
			asset("DashHub-Companion-0.2.3-beta.1.apk"),
			asset("DashHub-Companion.apk", 0),
			asset("DashHub-Companion.apk.sig"),
			asset("some-other-app.apk"),
		]),
		null
	);
});
