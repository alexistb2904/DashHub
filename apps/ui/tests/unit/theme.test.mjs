import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { asLook, contrast, customSheet, legible, lightAt, lookSheet, mix, paleAt, pickAccent, plainColor, readLook } from "../../src/core/theme.ts";

const at = (h, m = 0) => new Date(2026, 11, 6, h, m);
assert.equal(lightAt(undefined, at(12)), false);
assert.equal(lightAt({ accent: "#000" }, at(12)), false);
assert.equal(lightAt({ accent: "#000", mode: "light" }, at(3)), true);

const day = { accent: "#000", mode: "hours", from: "09:00", to: "18:00" };
assert.deepEqual(
	[8, 9, 12, 17, 18, 23].map((h) => lightAt(day, at(h))),
	[false, true, true, true, false, false]
);
assert.equal(lightAt(day, at(8, 59)), false);
assert.equal(lightAt({ ...day, from: "22:00", to: "06:00" }, at(23)), true, "a range can cross midnight");
assert.equal(lightAt({ ...day, from: "22:00", to: "06:00" }, at(12)), false);
assert.equal(lightAt({ accent: "#000", mode: "hours" }, at(10)), true, "09:00 to 18:00 when no hours are set");

const sun = { accent: "#000", mode: "sun", from: "10:00", to: "11:00" };
const sky = { rise: at(8, 28).getTime() / 1000, set: at(16, 54).getTime() / 1000 };
assert.deepEqual(
	[8, 9, 16, 17].map((h) => lightAt(sun, at(h), sky)),
	[false, true, true, false]
);
assert.equal(lightAt(sun, at(10, 30)), true, "without weather the hours apply");
assert.equal(lightAt(sun, at(12)), false);

const system = { accent: "#000", mode: "system", from: "09:00", to: "18:00" };
assert.deepEqual(
	[true, false].map((pc) => lightAt(system, at(3), undefined, pc)),
	[true, false],
	"system ignores the hours"
);

const good = {
	dashhub_theme: 1,
	name: " Arcade ",
	accent: "#F36",
	dark: { ground: "#050505", tile: "#111111", text: "#eeeeee" },
	radius: 99,
	blur: -3,
	opacity: -1,
	nav: "slim",
	keys: "huge",
	font: "mono",
	extra: "dropped",
};
const look = readLook(good);
assert.deepEqual(look, {
	dashhub_theme: 1,
	id: "arcade",
	name: "Arcade",
	accent: "#ff3366",
	dark: { ground: "#050505", tile: "#111111", text: "#eeeeee" },
	font: "mono",
	radius: 28,
	opacity: 0,
	nav: "slim",
});
assert.equal(readLook(null), "settings.theme_error_not_theme");
assert.equal(readLook([]), "settings.theme_error_not_theme");
assert.equal(readLook({ name: "x", accent: "#fff" }), "settings.theme_error_not_theme", "a file without the version is not a theme");
assert.equal(readLook({ ...good, dashhub_theme: 2 }), "settings.theme_error_newer");
assert.equal(readLook({ ...good, name: "  " }), "settings.theme_error_name");
assert.equal(readLook({ ...good, accent: "red" }), "settings.theme_error_color");
assert.equal(
	readLook({ ...good, dark: { ground: "#000", tile: "#111", text: "#fff;} body{display:none" } }),
	"settings.theme_error_color",
	"a value that would escape the stylesheet is refused"
);
assert.equal(readLook({ ...good, dark: { ground: "#000" } }), "settings.theme_error_color", "a palette is whole or absent");
assert.equal(asLook({ ...good, font: "constructor" }).font, "constructor", "a font name is quoted, never looked up on the prototype");
assert.equal(asLook({ ...good, font: 'x"; } body { display: none' }).font, undefined, "a font that would escape is dropped");
assert.equal(asLook({ ...good, id: "../../etc" }).id, "arcade");
assert.equal(asLook("junk"), undefined);

const sheet = lookSheet(look);
assert.match(sheet, /^:root,\.deck-tint\{/);
assert.match(sheet, /--t-r:28px;--t-round:2/);
assert.match(sheet, /--t-glass:0[;}]/);
assert.match(sheet, /--t-font:ui-monospace/);
assert.ok(!sheet.includes("[data-light]"), "no light palette, the default light tokens stay");
assert.ok(!sheet.includes("--t-blur"), "no blur unless asked");
const withFont = asLook({ ...good, fontFile: "0123456789abcdef01234567.woff2", fontName: "My Font" });
assert.equal(withFont.fontName, "My Font");
assert.match(lookSheet(withFont), /^@font-face\{font-family:"dashhub-0123456789ab";src:url\("\/photos\/0123456789abcdef01234567\.woff2"\)/);
assert.match(lookSheet(withFont), /--t-font:"dashhub-0123456789ab", ui-monospace/);
assert.equal(asLook({ ...good, fontFile: "../../secret.woff2" }).fontFile, undefined, "only a stored font file name is kept");
assert.equal(lookSheet(undefined), "");
assert.match(lookSheet(asLook({ ...good, font: "Fira Sans" })), /--t-font:"Fira Sans", "Google Sans"/);

assert.equal(customSheet("@import url(https://x.invalid/a.css);\n.tile{color:red}"), "\n.tile{color:red}");
assert.equal(customSheet("a".repeat(70000)).length, 65536);
assert.equal(mix("#000000", "#ffffff", 0.5), "#808080");

const pixels = (rgb, n = 64) => Array.from({ length: n }, () => [...rgb, 255]).flat();
assert.equal(pickAccent(pixels([128, 128, 128])), undefined, "a grey picture gives no accent");
assert.equal(pickAccent([...pixels([30, 90, 220], 40), ...pixels([20, 20, 20], 24)]), "#1e5adc");
assert.equal(pickAccent(pixels([250, 120, 30], 4)), "#fa781e");

const builtin = JSON.parse(readFileSync(new URL("../../../server/dashhub/assets/themes.json", import.meta.url), "utf8"));
assert.ok(builtin.length >= 4);
for (const raw of builtin) {
	const l = readLook(raw);
	assert.equal(typeof l, "object", `${raw.id}: ${l}`);
	assert.deepEqual(l, raw, `${raw.id} is already clean`);
	for (const mode of ["dark", "light"]) {
		const p = l[mode];
		assert.deepEqual(legible(p), p, `${l.id} ${mode}: nothing to correct`);
		for (const on of [p.tile, p.ground, mix(p.tile, p.text, 0.09)]) {
			assert.ok(contrast(p.text, on) >= 7, `${l.id} ${mode}: text ${contrast(p.text, on).toFixed(2)}`);
			assert.ok(contrast(mix(p.text, p.tile, 0.28), on) >= 4.5, `${l.id} ${mode}: secondary text ${contrast(mix(p.text, p.tile, 0.28), on).toFixed(2)}`);
		}
	}
}

{
	const look = readLook({
		dashhub_theme: 1,
		name: "Leaky",
		accent: "#336699",
		css: '@import "https://x.test/a.css"; .tile { background: url(https://x.test/p.png) } .a { background: u\\72 l(//x.test/q) } .b { background: image-set("http://x.test/r" 1x) } .c { background: url(data:image/png;base64,AAAA) } .d { color: red }',
	});
	assert.ok(!/\/\/|https?:|@import|\\/.test(look.css), look.css);
	assert.ok(look.css.includes("data:image/png;base64,AAAA"));
	assert.ok(look.css.includes(".d { color: red }"));
	assert.equal(readLook({ dashhub_theme: 1, name: "Plain", accent: "#336699" }).css, undefined);
}

{
	// What the screens get after any number of readings: a theme is read when it is imported, kept and worn.
	const worn = (css) => {
		let out = css;
		for (let i = 0; i < 4; i++) out = customSheet(readLook({ dashhub_theme: 1, name: "Sly", accent: "#336699", css: out }).css ?? "");
		return out;
	};
	const sly = [
		"@im@im@im@im@im@import a;port b;port c;port d;port e;port url(data:text/css;base64,QUJD);",
		"@im\\port url(data:text/css;base64,QUJD);",
		".np-key:active{background:url(https:sly-552718.invalid/k)}",
		".a{background:url(HTTP:sly-552718.invalid/k)}",
		'.a{background:url("/\t/sly-552718.invalid/k")}',
		'.a{background:url("ht\ttps:/\t/sly-552718.invalid/k")}',
		".a{background:url(ht//tps:sly-552718.invalid/k)}",
		".a{background:url(ht\\tps:sly-552718.invalid/k)}",
		".a{background:url(/https:///sly-552718.invalid/k)}",
		'.a{background:image-set("ftp:sly-552718.invalid/k" 1x)}',
	];
	for (const css of sly) {
		const out = (readLook({ dashhub_theme: 1, name: "Sly", accent: "#336699", css }).css ?? "") + worn(css);
		assert.ok(!/\/\/|https?:|ftp:|[a-z]:\/|@import|\\|\t/i.test(out), `${JSON.stringify(css)} leaves ${JSON.stringify(out)}`);
	}
	assert.equal(worn(".tile{color:red;background:url(data:image/png;base64,AAAA)}"), ".tile{color:red;background:url(data:image/png;base64,AAAA)}");
}

{
	const hidden = { ground: "#101010", tile: "#111111", text: "#121212" };
	const pale = { ground: "#dcd5d1", tile: "#ebe6e3", text: "#26211f" };
	const theme = (more) => readLook({ dashhub_theme: 1, name: "Void", accent: "#336699", ...more });
	const strict = theme({ exact: true, dark: hidden, light: pale });
	assert.ok(lookSheet(strict).includes(":root,.deck-tint{--ground:#101010"), "a theme that wants its exact colours has them");
	assert.ok(lookSheet(strict, true).includes(":root[data-light],.deck-tint[data-light]{--ground:#dcd5d1"));
	const editor = lookSheet(strict, false, false);
	assert.ok(editor.includes(".deck-tint{--ground:#101010"), "the previews too");
	assert.ok(!/:root\{[^}]*--text:#121212/.test(editor), "and the editor around them stays readable: it is the way back");
	assert.ok(lookSheet(strict, false, true).includes(":root[data-light]{--ground:#dcd5d1"), "the editor can be light around dark screens");
	assert.ok(!lookSheet(theme({ dark: hidden })).includes("--text:#121212"), "otherwise text nobody could read is corrected");
	assert.equal(lookSheet(theme({ dark: hidden }), true), "", "no light palette, the default light colours stay");

	const black = { ground: "#000000", tile: "#1c1c1e", text: "#f5f5f7" };
	const amoled = lookSheet(theme({ dark: black }), false, false);
	assert.match(amoled, /\.deck-tint\{--ground:#000000/, "the previews stay black");
	assert.match(amoled, /:root\{--ground:#111112/, "and the editor around them does not");
	assert.match(lookSheet(theme({ dark: { ...black, desk: "#202020" } }), false, false), /:root\{--ground:#202020/);

	assert.equal(paleAt(undefined, true), true);
	assert.equal(paleAt(theme({ dark: pale }), false), true, "light colours in the dark palette are a light theme for the widgets");
	assert.ok(lookSheet(theme({ dark: pale })).includes(":root[data-light],.deck-tint[data-light]{--ground:#dcd5d1"));
	assert.equal(paleAt(theme({ light: black }), true), false);
	assert.match(lookSheet(theme({ dark: { ground: "#101030", tile: "#22226a", text: "#eeeeff" } })), /--a-lo:0\.4/, "the accent stays apart from a coloured tile");
	for (const raw of builtin) for (const mode of [false, true]) assert.ok(!lookSheet(readLook(raw), mode).includes("--a-lo"), `${raw.id} keeps its accent`);
	const ends = ["#000000", "#ffffff", "#777777", "#ff0000", "#0000ff", "#ffff00", "#1c1c1e"];
	for (const ground of ends)
		for (const tile of ends)
			for (const text of ends) {
				const p = legible({ ground, tile, text });
				const name = JSON.stringify({ ground, tile, text, p });
				assert.ok(contrast(p.text, p.tile) >= 4.4 && contrast(p.text, p.ground) >= 4.4, `text ${name}`);
				assert.ok(contrast(p.tile, p.ground) >= 1.06, `tiles ${name}`);
			}
}

for (const color of ["#1c5133", "oklch(0.5 0.1 200)", "rgb(0 0 0 / 0.3)", "var(--accent)", "burlywood", "linear-gradient(160deg, #000, #333)"])
	assert.equal(plainColor(color), color);
for (const color of ["url(https://sly-552718.invalid/x)", "URL (x)", 'image-set("x" 1x)', "u\\72l(x)", "image('x')", 7, undefined])
	assert.equal(plainColor(color), undefined, String(color));

const seeThrough = asLook({ dashhub_theme: 1, id: "clear", name: "Clear", accent: "#86393f", clear: true, dark: { ground: "#000000", tile: "#101010", text: "#ffffff" } });
for (const day of [false, true]) assert.match(lookSheet(seeThrough, day), /--page:transparent/);
assert.doesNotMatch(lookSheet({ ...seeThrough, clear: undefined }, true), /--page/);

const vivid = { dashhub_theme: 1, id: "v", name: "V", accent: "#ffd84d", dark: { ground: "#101030", tile: "#22226a", text: "#eeeeff" } };
assert.equal(readLook({ ...vivid, vivid: true }).vivid, true);
assert.equal(readLook({ ...vivid, vivid: "yes" }).vivid, undefined);
assert.ok(!lookSheet(readLook({ ...vivid, vivid: true })).includes("--a-lo"), "a vivid accent stays the picked colour");

console.log("theme ok");
