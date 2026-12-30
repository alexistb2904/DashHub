import assert from "node:assert/strict";
import { test } from "node:test";
import sharp from "sharp";
import { useLocaleFrom } from "../app/i18n.ts";
import english from "../app/locales/en/store.json" with { type: "json" };

process.env.DATABASE_URL ??= "postgres://localhost/unused";
useLocaleFrom(() => ({ lang: "en", strings: english }));
const raw = sharp({ create: { width: 2400, height: 1200, channels: 3, background: "#86393f" } });
const tiff = await raw.clone().tiff().toBuffer();
const { compress } = await import("../server/pictures/imgur.ts");

test("every accepted format comes out as a small WebP without its metadata", async () => {
	for (const format of ["png", "jpeg", "webp", "gif", "avif"] as const) {
		const file = await raw
			.clone()
			.withExif({ IFD0: { Copyright: "secret" } })
			.toFormat(format)
			.toBuffer();
		const meta = await sharp(await compress(file)).metadata();
		assert.deepEqual([meta.format, meta.width, meta.height, meta.exif], ["webp", 1920, 960, undefined], format);
	}
});

test("anything else is refused, whatever its name says", async () => {
	const svg = '<svg xmlns="http://www.w3.org/2000/svg" width="9" height="9"><rect width="9" height="9"/></svg>';
	for (const file of [svg, "%PDF-1.4\n", "<html><script>alert(1)</script></html>", "MZ\x90\0", "\x89PNG\r\n\x1a\nnot really"])
		await assert.rejects(compress(Buffer.from(file, "latin1")), /PNG|couldn/, file);
	await assert.rejects(compress(tiff), /Use a PNG/);
});
