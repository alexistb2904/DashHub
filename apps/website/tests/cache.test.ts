import assert from "node:assert/strict";
import { test } from "node:test";
import { cached, forget, limited, limitedKey, sweep } from "../server/cache.ts";

test("one load per key while fresh", async () => {
	let n = 0;
	const load = async () => ++n;
	assert.equal(await cached("a", 60_000, load), 1);
	assert.equal(await cached("a", 60_000, load), 1);
	assert.equal(await cached("b", 60_000, load), 2);
});

test("a failed load is not kept", async () => {
	await assert.rejects(
		cached("c", 60_000, async () => {
			throw new Error("x");
		})
	);
	assert.equal(await cached("c", 60_000, async () => 3), 3);
});

test("limits each address per bucket, last forwarded entry wins", () => {
	const from = (ip: string) => new Request("http://x", { headers: { "x-forwarded-for": `1.1.1.1, ${ip}` } });
	assert.equal(limited(from("2.2.2.2"), "t", 2), false);
	assert.equal(limited(from("2.2.2.2"), "t", 2), false);
	assert.equal(limited(from("2.2.2.2"), "t", 2), true);
	assert.equal(limited(from("3.3.3.3"), "t", 2), false);
});

test("behind Cloudflare, two visitors of the same edge have their own limit", () => {
	const from = (ip: string) => new Request("http://x", { headers: { "cf-connecting-ip": ip, "x-forwarded-for": `${ip}, 172.64.0.1` } });
	assert.equal(limited(from("2.2.2.2"), "cf", 1), false);
	assert.equal(limited(from("2.2.2.2"), "cf", 1), true);
	assert.equal(limited(from("3.3.3.3"), "cf", 1), false);
});

test("forget drops the keys under a prefix only", async () => {
	let n = 0;
	const load = async () => ++n;
	await cached("share:list:a", 60_000, load);
	await cached("other:a", 60_000, load);
	forget("share:");
	assert.equal(await cached("share:list:a", 60_000, load), 3);
	assert.equal(await cached("other:a", 60_000, load), 2);
});

test("a sweep drops only what is out of date", async () => {
	let n = 0;
	const load = async () => ++n;
	await cached("short", 1000, load);
	await cached("long", 60_000, load);
	limitedKey("swept", 1);
	sweep(Date.now() + 2000);
	assert.equal(await cached("long", 60_000, load), 2);
	assert.equal(await cached("short", 1000, load), 3);
	assert.equal(limitedKey("swept", 1), true);
});
