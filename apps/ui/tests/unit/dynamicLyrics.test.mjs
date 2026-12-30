import assert from "node:assert/strict";
import test from "node:test";
import { aroundLayout, compositionAt, layoutPhrase, pickAccent, planLyrics, posterLayout, roundsOf, wordMotion } from "../../../../plugins/_shared/dynamic-lyrics.js";

test("a repeated chorus gets the same composition after a seek", () => {
	const plan = planLyrics({
		lines: [
			[0, "Take me home"],
			[2, "Through the night"],
			[7.3, "A different verse"],
			[9, "Take me home"],
			[11, "Through the night"],
		],
	});
	const first = compositionAt(plan, 0.4)[0];
	assert.ok(first.chorus);
	assert.equal(first.signature, compositionAt(plan, 9.4)[0].signature);
	assert.equal(first.signature, compositionAt(plan, 0.4)[0].signature);
	assert.equal(compositionAt(plan, 5.5).length, 0);
});

test("explicit voices overlap and outlast their lead with independent timestamps", () => {
	const plan = planLyrics({
		voices: [
			[1, 2, "Stay (with me)", [[1, 2, "Stay (with me)"]], "lead", "v1", true],
			[1.5, 3.8, "oh", [[1.5, 3.8, "oh"]], "back", "v1"],
			[2, 4, "Hold", [[2, 4, "Hold"]], "duet", "v2"],
			[2.4, 3.5, "Right here", [], "lead", "v1"],
		],
	});
	assert.equal(plan.cues.filter((cue) => cue.role === "back").length, 1);
	assert.ok(
		plan.cues
			.filter((cue) => cue.role === "lead")
			.flatMap((cue) => cue.words)
			.some((word) => word.text.includes("("))
	);
	assert.deepEqual(
		compositionAt(plan, 2.8).map((cue) => cue.role),
		["lead", "duet", "back"]
	);
	assert.deepEqual(
		compositionAt(plan, 3.75).map((cue) => cue.role),
		["lead", "duet", "back"]
	);
	assert.ok(compositionAt(plan, 3.95).some((cue) => cue.role === "back"));
	assert.ok(compositionAt(plan, 4.2).every((cue) => cue.role !== "back"));
});

test("TTML singer IDs and backing metadata elsewhere do not suppress a parenthetical reply", () => {
	const plan = planLyrics({
		voices: [
			[
				1,
				3.4,
				"You know (Yes baby)",
				[
					[1, 1.4, "You "],
					[1.4, 2, "know "],
					[2, 2.4, "(Yes "],
					[2.4, 2.6, "ba"],
					[2.6, 3.4, "by)"],
				],
				"lead",
				"v1",
			],
			[4, 5, "Here (with me)", [], "lead", "v1", true],
			[4.1, 4.7, "oh", [], "back", "v2", true],
		],
	});
	const [main, back] = compositionAt(plan, 2.8);
	assert.deepEqual(
		main.words.map((word) => word.text),
		["You", "know"]
	);
	assert.deepEqual(
		back.words.map((word) => word.text),
		["Yes", "baby"]
	);
	assert.deepEqual(
		back.words[1].syllables.map((syllable) => syllable.start),
		[2.4, 2.6]
	);
	assert.equal(back.sungEnd, 3.4);
	assert.ok(back.end > back.sungEnd);
	assert.equal(
		compositionAt(plan, 4.5)[0]
			.words.map((word) => word.text)
			.join(" "),
		"Here (with me)"
	);
});

test("a very short backing timestamp stays legible across the next line", () => {
	const plan = planLyrics({
		lines: [
			[
				1,
				"Stay (Hey)",
				[
					[1, 1.6, "Stay "],
					[1.7, 1.72, "(Hey)"],
				],
			],
			[2, "Here we are"],
		],
	});
	const back = plan.cues.find((cue) => cue.role === "back");
	assert.equal(back.start, 1.7);
	assert.equal(back.sungEnd, 1.72);
	assert.ok(!compositionAt(plan, 1.69).includes(back));
	assert.ok(compositionAt(plan, 2.46).includes(back));
	assert.ok(!compositionAt(plan, 2.65).includes(back));
});

test("a lingering reply leaves room for a newer backing vocal", () => {
	const plan = planLyrics({
		voices: [
			[1, 1.025, "Hey", [], "back", "v2"],
			[1.2, 1.22, "Oh", [], "back", "v3"],
			[1.4, 1.42, "Yeah", [], "back", "v4"],
		],
	});
	assert.deepEqual(
		compositionAt(plan, 1.7).map((cue) => cue.words[0].text),
		["Oh", "Yeah"]
	);
});

test("individually marked backing words can coexist with a plain parenthetical reply", () => {
	const plan = planLyrics({
		lines: [
			[
				1,
				"Here (yeah) oh",
				[
					[1, 1.5, "Here "],
					[1.5, 2, "(yeah) "],
					[2, 2.4, "oh", 1],
				],
			],
		],
	});
	assert.deepEqual(
		compositionAt(plan, 1.8).map((cue) => cue.words.map((word) => word.text)),
		[["Here"], ["yeah", "oh"]]
	);
});

test("syllables form one held word and nested parentheses are a fallback lane", () => {
	const plan = planLyrics({
		lines: [
			[
				1,
				"Again (oh (yeah)) later",
				[
					[1, 1.2, "A"],
					[1.2, 2.6, "gain "],
					[1.4, 1.6, "(oh "],
					[1.6, 2.8, "(yeah)) "],
					[2.7, 3.1, "later"],
				],
			],
		],
	});
	const [{ words }, back] = compositionAt(plan, 1.8);
	assert.deepEqual(
		words.map((word) => word.text),
		["Again", "later"]
	);
	assert.equal(words[0].syllables.length, 2);
	assert.equal(words[0].end, 2.6);
	assert.deepEqual(
		back.words.map((word) => word.text),
		["oh", "yeah"]
	);
});

test("rapid and repeated words keep their provider's line boundaries and real interludes", () => {
	const plan = planLyrics({
		lines: [
			[0, Array(18).fill("go").join(" ")],
			[1.75, "On"],
			[10, "Stay"],
		],
	});
	assert.equal(plan.cues.length, 3);
	assert.equal(plan.cues[0].words.length, 18);
	assert.ok(plan.cues[0].pace > plan.cues.at(-1).pace);
	assert.ok(plan.cues[0].words.some((word) => word.repeat > 1));
	assert.deepEqual(compositionAt(plan, 7), []);
});

test("vertical staggering is reserved for occasional short rhythmic phrases", () => {
	const lines = Array.from({ length: 96 }, (_, i) => {
		const text = i % 2 ? `Run with me now ${i} never turn around again` : `Run with me now ${i}`;
		const at = i * 4;
		return [at, text, text.split(" ").map((word, j) => [at + j * 0.16, at + (j + 1) * 0.16, word])];
	});
	const { cues } = planLyrics({ lines });
	const staggered = cues.filter((cue) => cue.zigzag);
	assert.ok(staggered.length > 0 && staggered.length < cues.length / 4);
	assert.ok(staggered.every((cue) => cue.words.length <= 6));
	assert.deepEqual(
		planLyrics({ lines }).cues.map((cue) => cue.zigzag),
		cues.map((cue) => cue.zigzag)
	);
});

test("a whole phrase fits first, wraps when needed, and paginates only with a real space constraint", () => {
	const advances = Array(18).fill(1.7);
	const wide = layoutPhrase(advances, 1000, 120, 45, 24, "diagonal", 9);
	assert.equal(wide.split, "");
	assert.deepEqual(wide.pages, [[0, 18]]);
	const tall = layoutPhrase(advances, 480, 180, 45, 24, "diagonal", 9);
	assert.equal(tall.split, "diagonal");
	assert.deepEqual(tall.pages, [[0, 18]]);
	const small = layoutPhrase(advances, 120, 36, 24, 16, "diagonal", 9);
	assert.equal(small.split, "");
	assert.ok(small.pages.length > 1);
	assert.equal(small.pages[small.pages.length - 1][1], 18);
});

test("a full sentence stays readable during the breath that follows its final word", () => {
	const text = "Before all I heard was the silence fall again";
	const timed = text.split(" ").map((word, i) => [1 + i * 0.2, 1.2 + i * 0.2, word]);
	const plan = planLyrics({
		lines: [
			[1, text, timed],
			[4.6, "Then it starts again"],
			[12, "Alone"],
		],
	});
	const line = compositionAt(plan, 1.8)[0];
	assert.equal(line.words.map((word) => word.text).join(" "), text);
	assert.equal(compositionAt(plan, 3.65)[0], line);
	assert.notEqual(compositionAt(plan, 4.6)[0], line);
	assert.deepEqual(compositionAt(plan, 11), []);
});

test("split phrases choose distinct layouts and preserve word order", () => {
	const lines = Array.from({ length: 60 }, (_, i) => {
		const text = "Way " + i + " through the light";
		const start = i * 5;
		return [start, text, text.split(" ").map((word, j) => [start + j * 0.4, start + (j + 1) * 0.4, word])];
	});
	const plan = planLyrics({ lines });
	const splits = plan.cues.filter((cue) => cue.split);
	assert.deepEqual(new Set(splits.map((cue) => cue.split)), new Set(["diagonal", "columns", "answer"]));
	assert.ok(splits.slice(3).some((cue, i) => cue.split !== splits[i].split));
	for (const cue of splits) {
		assert.ok(cue.pivot > 0 && cue.pivot < cue.words.length);
		assert.equal(compositionAt(plan, cue.start + 0.2)[0].split, cue.split);
		assert.equal(cue.words.map((word) => word.text).join(" "), lines[cue.start / 5][1]);
	}
});

test("word accents favor different visual effects depending on musical character", () => {
	const sample = (profile) => Array.from({ length: 240 }, (_, seed) => pickAccent(seed, profile));
	const soft = sample("soft"),
		strong = sample("strong"),
		rhythm = sample("rhythm");
	const gentle = (effect) => ["hollow", "duotone", "outline"].includes(effect);
	const impact = (effect) => ["stamp", "stack", "cut"].includes(effect);
	assert.ok(soft.filter(gentle).length > strong.filter(gentle).length + 70);
	assert.ok(strong.filter(impact).length > soft.filter(impact).length + 70);
	assert.ok(rhythm.filter((effect) => effect === "cut").length > soft.filter((effect) => effect === "cut").length + 25);
	assert.deepEqual(new Set([...soft, ...strong, ...rhythm]), new Set(["outline", "stamp", "cut", "stack", "hollow", "fold", "duotone", "neon", "glitch"]));
	for (const sequence of [soft, strong, rhythm]) assert.ok(sequence.slice(3).some((effect, i) => effect !== sequence[i]));
});

test("phrases get seeded variations and repeated choruses keep their visual identity", () => {
	const data = {
		lines: [
			[0, "Stay with me"],
			[4, "Fall into light"],
			[8, "Wait for summer"],
			[12, "Shout it louder"],
			[16, "Stay with me"],
		],
	};
	const plan = planLyrics(data);
	const firstWord = (pos) => compositionAt(plan, pos)[0].words[0].effect;
	assert.ok(new Set([0.2, 4.2, 8.2, 12.2].map(firstWord)).size > 1);
	assert.equal(firstWord(0.2), firstWord(16.2));
	assert.equal(firstWord(0.2), planLyrics(data).cues[0].words[0].effect);
	const repeated = planLyrics({ lines: [[0, "Go go go"]] }).cues[0].words;
	assert.ok(new Set(repeated.map((word) => word.effect)).size > 1);
});

test("a line without word timing comes in whole when asked, and timed lines keep their words", () => {
	const lines = [
		[0, "Take me home tonight", []],
		[
			4,
			"Stay here",
			[
				[4, 4.5, "Stay "],
				[5, 5.6, "here"],
			],
		],
	];
	const guessed = planLyrics({ lines }).cues[0].words;
	assert.ok(guessed.at(-1).start > guessed[0].start + 0.5);
	const plan = planLyrics({ lines }, true);
	assert.ok(plan.cues[0].whole);
	assert.ok(plan.cues[0].words.every((word) => word.start === 0 && word.end <= 0.2));
	assert.ok(plan.cues[0].sungEnd > 2);
	assert.ok(!plan.cues[1].whole);
	assert.deepEqual(
		plan.cues[1].words.map((word) => word.start),
		[4, 5]
	);
});

test("repeats inside a line are found, whether a word or a phrase comes back", () => {
	assert.deepEqual(roundsOf("let it go let it go".split(" ")), [0, 3]);
	assert.deepEqual(roundsOf("run run run".split(" ")), [0, 1, 2]);
	assert.deepEqual(roundsOf("around the world around the".split(" ")), null);
	assert.equal(roundsOf(["no", "no"]), null);
	assert.equal(roundsOf("let it be let it go".split(" ")), null);
});

test("the text tells a whisper from a shout, and a stage direction is not shown", () => {
	const { cues } = planLyrics({
		lines: [
			[0, "[whispered] come closer"],
			[4, "I AM ON FIRE"],
			[8, "[Chorus]"],
			[9, "Stop!!"],
			[13, "Just walking home"],
			[17, "And then I left"],
		],
	});
	assert.deepEqual(
		cues.map((cue) => cue.tone),
		["whisper", "shout", "shout", "", ""]
	);
	assert.deepEqual(
		cues[0].words.map((word) => word.text),
		["come", "closer"]
	);
	const capitals = planLyrics({
		lines: [
			[0, "ALL OF IT"],
			[4, "IS WRITTEN"],
			[8, "LIKE THIS"],
		],
	});
	assert.ok(capitals.cues.every((cue) => !cue.tone));
});

test("a second singer never moves the first one", () => {
	const plan = planLyrics({
		voices: [
			[1, 3, "I will wait", [], "duet", "v2"],
			[2, 5, "for you", [], "lead", "v1"],
			[4, 6, "always here", [], "duet", "v2"],
		],
	});
	assert.deepEqual(
		plan.cues.map((cue) => cue.place),
		["partner", "main", "partner"]
	);
	const places = new Map();
	for (const { cues } of plan.timeline)
		for (const cue of cues) {
			assert.equal(places.get(cue) ?? cue.place, cue.place);
			places.set(cue, cue.place);
		}
});

test("a line sung again at once keeps its look, and long silences are known", () => {
	const plan = planLyrics({
		lines: [
			[6, "Around the world"],
			[8, "Around the world"],
			[10, "Around the world"],
			[30, "Over"],
		],
	});
	assert.deepEqual(
		plan.cues.slice(0, 3).map((cue) => cue.streak),
		[0, 1, 2]
	);
	assert.equal(new Set(plan.cues.slice(0, 3).map((cue) => cue.signature)).size, 1);
	assert.deepEqual(
		plan.breaks.map(({ start }) => start === 0),
		[true, false, false],
		"the introduction, the silence and what follows the last line"
	);
	const song = planLyrics({
		lines: [
			[3, "One"],
			[6.2, "Two"],
			[9.7, "Three"],
			[15, "Four"],
		],
	});
	for (let at = 0; at < 60; at += 0.1)
		assert.ok(compositionAt(song, at).length || song.breaks.some(({ start, end }) => start <= at && end > at), `nothing is shown at ${at.toFixed(1)} s`);
});

test("a poster fits the widget, whatever its shape", () => {
	const advances = [2.1, 1.2, 3.4, 0.9, 2.6];
	for (const [width, height] of [
		[640, 130],
		[300, 300],
		[900, 480],
		[160, 400],
	]) {
		for (let seed = 0; seed < 5; seed++) {
			const layout = posterLayout(advances, width, height, 150, 14, seed);
			if (!layout) continue;
			const rows = layout.rows.map(({ from, to, size }) => ({
				wide: (advances.slice(from, to).reduce((a, b) => a + b) - 0.38) * size * layout.font,
				high: size * layout.font,
			}));
			assert.ok(
				rows.every((row) => row.wide <= width + 0.01),
				`${width}x${height}`
			);
			assert.ok(rows.reduce((sum, row) => sum + row.high, 0) <= height);
			assert.deepEqual(
				layout.rows.flatMap(({ from, to }) => advances.slice(from, to)),
				advances
			);
		}
	}
});

test("each word ends still, and its frames are in order", () => {
	const cue = { signature: 1, layout: "wave", split: "" };
	for (const tone of ["", "whisper", "shout"])
		for (const length of [0.04, 0.2, 0.3, 0.9, 3])
			for (const more of [{}, { stutter: true }, { asks: true }, { fades: true }, { loud: true }, { stutter: true, asks: true }, { stutter: true, fades: true }]) {
				const { frames, total } = wordMotion({ start: 0, end: length, ...more }, { index: 1, count: 4, ink: 2, cue, tone });
				assert.ok(total >= length);
				assert.equal(frames[frames.length - 1].offset, 1);
				frames.forEach((frame, i) => assert.ok(!i || frame.offset >= frames[i - 1].offset, JSON.stringify({ tone, length, more })));
			}
});

test("a finished line does not come back when the other singer ends", () => {
	const { timeline } = planLyrics({
		lines: [],
		voices: [
			[8, 10, "I was here before", [], "lead", "v1"],
			[10, 11, "and I came after", [], "lead", "v2"],
			[12.4, 14, "now it is me again", [], "lead", "v1"],
		],
	});
	const seen = timeline.map(({ cues }) => cues[0]?.start).filter((start) => start !== undefined);
	assert.deepEqual([...new Set(seen)], [8, 10, 12.4]);
	assert.deepEqual(
		seen,
		[...seen].sort((a, b) => a - b)
	);
});

test("Japanese is cut into words, with or without timing", { skip: !globalThis.Intl?.Segmenter }, () => {
	const text = "君の名前を呼ぶ";
	const plain = planLyrics({ lines: [[0, text]] }).cues[0].words.map((word) => word.text);
	assert.ok(plain.length > 1 && plain.join("") === text);
	const timed = [...text].map((letter, i) => [i * 0.2, (i + 1) * 0.2, letter]);
	assert.deepEqual(
		planLyrics({ lines: [[0, text, timed]] }).cues[0].words.map((word) => word.text),
		plain
	);
});

test("around a circle, a line crosses from left to right and two short words stay together", () => {
	const words = [2, 2, 3, 2, 3, 2];
	const long = aroundLayout(words, 300, 400, 80, 3, false);
	assert.deepEqual([long.split, long.pivot, long.halves.map((rows) => rows.length > 0)], ["around", 3, [true, true]]);
	for (const [half, from] of [
		[long.halves[0], 0],
		[long.halves[1], 3],
	])
		for (const row of half) assert.ok(words.slice(from + row.from, from + row.to).reduce((sum, wide) => sum + wide, 0) * long.font <= 300.01);
	assert.deepEqual(
		aroundLayout([1, 1, 1], 300, 400, 80, 2, true).halves.map((rows) => rows.length > 0),
		[true, true]
	);
	assert.deepEqual(
		aroundLayout([2, 2], 300, 400, 80, 1, false).halves.map((rows) => rows.length > 0),
		[true, false]
	);
	assert.deepEqual(
		aroundLayout([2, 2], 300, 400, 80, 1, true).halves.map((rows) => rows.length > 0),
		[false, true]
	);
});
