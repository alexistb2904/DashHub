import assert from "node:assert/strict";
import { backupOrigin, DisplayFailover, probeBackup } from "../../src/core/displayFailover.ts";

const primary = "http://192.168.1.10:8770",
	backup = "http://192.168.1.12:8770";
assert.equal(backupOrigin(backup + "/", primary), backup);
for (const invalid of [
	null,
	12,
	"http://",
	"/relative",
	primary,
	backup + "/edit",
	backup + "?key=secret",
	backup + "#token",
	"http://user:pass@192.168.1.12:8770",
	"file:///tmp",
	"javascript:void(0)",
]) {
	assert.equal(backupOrigin(invalid, primary), null, String(invalid));
}
assert.equal(backupOrigin(backup, "https://primary.test"), null, "HTTPS must not downgrade");

const client = new DisplayFailover();
const attempts = [],
	navigations = [];
const move = (url) => navigations.push(url);
const probe = async (origin) => (attempts.push(origin), true);
const visible = () => true;
assert.equal(await client.missed(visible, probe, move), false, "opt-in only");
client.configure(backup, primary);
assert.equal(client.retryDelay, null);
assert.equal(await client.missed(visible, probe, move), false, "ignore a single miss");
assert.equal(client.retryDelay, 5000);
assert.deepEqual(attempts, []);
assert.equal(await client.missed(() => false, probe, move), false, "hidden displays don't probe or navigate");
assert.deepEqual(attempts, []);
assert.equal(await client.missed(visible, async () => false, move), false, "stay on the loaded page while both hosts are down");
assert.deepEqual(navigations, []);
assert.equal(client.retryDelay, 10000);
for (let i = 0; i < 10; i++)
	await client.missed(
		visible,
		async () => {
			throw Error("offline");
		},
		move
	);
assert.equal(client.retryDelay, 30000);
let resolve;
const checking = client.missed(
	visible,
	() =>
		new Promise((done) => {
			resolve = done;
		}),
	move
);
client.recovered();
resolve(true);
assert.equal(await checking, false, "primary recovery cancels a stale accepted probe");
assert.equal(client.retryDelay, null);
await client.missed(visible, probe, move);
assert.equal(await client.missed(visible, probe, move), true);
assert.deepEqual(attempts, [backup]);
assert.deepEqual(navigations, [backup + "/"]);
assert.equal(await client.missed(visible, probe, move), false, "navigate once");

assert.equal(
	await probeBackup(backup, async (url, opts) => {
		assert.equal(url, backup + "/api/display-ready");
		assert.equal(opts.credentials, "omit");
		assert.equal(opts.redirect, "error");
		assert.equal(opts.referrerPolicy, "no-referrer");
		assert.equal(opts.mode, "cors");
		assert.equal(opts.cache, "no-store");
		return new Response("dashhub-display-ready-v1");
	}),
	true
);
assert.equal(await probeBackup(backup, async () => new Response("OK")), false, "only an explicit DashHub marker counts");
assert.equal(await probeBackup(backup, async () => new Response("dashhub-display-ready-v1", { status: 403 })), false, "mirrors screen authorization");
assert.equal(
	await probeBackup(backup, async () => {
		throw Error("CORS / timeout");
	}),
	false
);

console.log("display failover: ok");
