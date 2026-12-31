import assert from "node:assert/strict";
import { test } from "node:test";
import { inAndroidApp, isPhone, osOf } from "../app/device.ts";

const ANDROID = "Mozilla/5.0 (Linux; Android 16; Pixel 9) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/142.0.0.0 Mobile Safari/537.36";
const IN_APP = "Mozilla/5.0 (Linux; Android 16; Pixel 9 Build/BP2A; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/142.0.0.0 Mobile Safari/537.36";
const IPHONE = "Mozilla/5.0 (iPhone; CPU iPhone OS 18_5 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.5 Mobile/15E148 Safari/604.1";

test("each device gets its own system", () => {
	assert.equal(osOf(ANDROID), "android");
	assert.equal(osOf(IN_APP), "android");
	assert.equal(osOf(IPHONE), "ios");
	assert.equal(osOf("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"), "windows");
	assert.equal(osOf("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15"), "mac");
	assert.equal(osOf("Mozilla/5.0 (X11; Linux x86_64; rv:140.0) Gecko/20100101 Firefox/140.0"), "linux");
	assert.equal(osOf(""), null);
	assert.deepEqual(
		[ANDROID, IPHONE].map((ua) => isPhone(osOf(ua))),
		[true, true]
	);
	assert.equal(isPhone(osOf("Windows NT 10.0")), false);
});

test("only the browser inside an Android app gets the download tip", () => {
	assert.equal(inAndroidApp(IN_APP), true);
	assert.equal(inAndroidApp(ANDROID), false);
	assert.equal(inAndroidApp(IPHONE), false);
});
