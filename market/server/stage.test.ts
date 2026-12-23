import assert from "node:assert/strict";
import { test } from "node:test";
import { SONGS, track } from "../demo/songs.ts";
import { reaction, readDeck, songAt, START } from "../app/stage.ts";

const sonar = (vol: number, muted = false) => ({ monitoring: { master: { vol, muted }, game: { vol: 0.72 }, chatRender: { vol: 0.8 }, media: { vol: 0.55 } } });

const song = { title: START.title, artist: START.artist, art: START.art, up_next: START.next };

test("a slice changes only its own part of the PC", () => {
	const pc = readDeck(START, { media: { ...song, playing: false, pos: 50, at: 100, dur: 214 } }, 130, 9000);
	assert.deepEqual(pc, { ...START, playing: false, pos: 50, at: 9000 });
	assert.equal(readDeck(START, { media: { playing: true, pos: 50, at: 100, dur: 214 } }, 130).pos, 80);
	assert.equal(readDeck(START, { sonar: sonar(0.9, true) }, 0).mix.master, 0);
	const house = {
		"light.floor_lamp": { on: false, level: 0.8 },
		"cover.living_blinds": { level: 0.4 },
		"climate.living": { target: 22 },
		"lock.front_door": { on: true },
	};
	assert.deepEqual(readDeck(START, { homeassistant_entities: [house] }, 0), { ...START, lamp: 0, blinds: 0.4, heat: 22, open: true });
});

test("says what the visitor changed and stays quiet when time passes", () => {
	assert.equal(reaction(START, { ...START, playing: false }), "The PC paused the song.");
	assert.equal(reaction(START, { ...START, asked: "lock", times: 1 }), "The PC is locked.");
	assert.equal(reaction(START, readDeck(START, { sonar: sonar(0.4) }, 0)), "Master at 40%.");
	assert.equal(reaction(START, { ...START, pos: 90, cpu: 60, gpu: 12 }), null);
});

test("the open Discord channel closes when the visitor mutes, and a locked PC stays locked", () => {
	const opened = { ...START, asked: "open_channel" };
	const muted = { discord: { mute: !START.muted, deaf: START.deaf } };
	assert.equal(readDeck(opened, muted, 0).asked, "");
	assert.equal(readDeck(opened, { discord: { mute: START.muted, deaf: START.deaf } }, 0).asked, "open_channel");
	assert.equal(readDeck({ ...START, asked: "lock" }, muted, 0).asked, "lock");
	assert.equal(readDeck(START, { pc: { do: "open_channel", n: 1 } }, 0).asked, "open_channel");
	assert.equal(readDeck({ ...START, times: 1 }, { pc: { do: "open_channel", n: 1 } }, 0).asked, "");
});

test("the song keeps its place while the PC shows something else", () => {
	const media = { playing: true, pos: 50, at: 100, dur: 214 };
	const pc = readDeck(START, { media }, 130, 9000);
	assert.equal(songAt(pc, 29000), 100);
	assert.equal(songAt(pc, 999000), 214);
	assert.equal(songAt(readDeck(START, { media: { ...media, playing: false } }, 130, 9000), 29000), 50);
	assert.equal(songAt(START, 29000), START.pos);
});

test("every song of the queue leads to the next one and its words fit in it", () => {
	const titles = SONGS.map((_, i) => track(i).up_next);
	assert.deepEqual(
		titles,
		[...SONGS.slice(1), SONGS[0]].map((s) => s.title)
	);
	assert.equal(track(0).title, START.title);
	for (const { lines, dur } of SONGS) assert.ok(lines.at(-1)![0] < dur && lines.every(([at], i) => !i || at > lines[i - 1][0]));
});
