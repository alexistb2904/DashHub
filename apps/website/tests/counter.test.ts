import assert from "node:assert/strict";
import { test } from "node:test";
import { tally } from "../server/downloads/counter.ts";

test("adds hits up and writes them in one batch", async () => {
	const writes: [number, number][][] = [];
	const t = tally(async (c) => writes.push([...c]), 60_000);
	t.add(1);
	t.add(1);
	t.add(2);
	await t.flush();
	await t.flush();
	assert.deepEqual(writes, [
		[
			[1, 2],
			[2, 1],
		],
	]);
});

test("keeps the counts of a failed write for the next one", async () => {
	let fail = true;
	const writes: [number, number][][] = [];
	const t = tally(async (c) => {
		if (fail) throw new Error("db down");
		writes.push([...c]);
	}, 60_000);
	t.add(7);
	await t.flush();
	fail = false;
	t.add(7);
	await t.flush();
	assert.deepEqual(writes, [[[7, 2]]]);
});
