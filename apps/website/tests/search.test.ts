import assert from "node:assert/strict";
import test from "node:test";
import { correct, headingFor, match } from "../app/search.ts";

const entry = (title: string, text = "", body = "") => ({ to: `/${title}`, title, text, body });
const titles = (q: string, ...entries: ReturnType<typeof entry>[]) => match(q, entries).map((e) => e.title);

test("the search ignores accents and puts a match in the title first", () => {
	assert.deepEqual(titles("telephone", entry("Écran", "un téléphone"), entry("Téléphone refusé"), entry("Musique")), ["Téléphone refusé", "Écran"]);
});

test("every word has to be there, unless no entry holds them all", () => {
	const qr = entry("Pair", "scan the QR code");
	const code = entry("Export", "copy the code");
	assert.deepEqual(titles("qr code", code, qr), ["Pair"]);
	assert.deepEqual(titles("qr code phone", code, qr), ["Pair"]);
	assert.deepEqual(titles("  ", code, qr), []);
	assert.deepEqual(titles("printer", code, qr), []);
});

test("a mistyped word becomes the closest known one, and a word with no neighbour stays", () => {
	const known = new Set(["discord", "spotify", "phone", "off"]);
	assert.equal(correct("discrod", known), "discord");
	assert.equal(correct("Spotfy phone", known), "spotify phone");
	assert.equal(correct("fff", known), "fff");
	assert.equal(correct("wxyzabc", known), "wxyzabc");
});

test("a word that is only in a heading leads to that heading", () => {
	const headings = [
		{ id: "kinds", text: "Kinds of field" },
		{ id: "choices", text: "Dynamic choices" },
	];
	assert.equal(headingFor("dynamic choices", "field()", headings)?.id, "choices");
	assert.equal(headingFor("field", "field()", headings), undefined);
	assert.equal(headingFor("printer", "field()", headings), undefined);
});
