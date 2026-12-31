import assert from "node:assert/strict";
import { fuzzy, rank } from "../../src/editor/search.ts";

assert.equal(fuzzy("", "Language"), 0);
assert.ok(fuzzy("lang", "Language") > fuzzy("gua", "Language"), "a word start beats a middle");
assert.ok(fuzzy("langage", "Language"), "one typo still matches");
assert.ok(fuzzy("ecran reconecter", "Écrans Cast reconnecter"), "accents and a missing letter");
assert.ok(fuzzy("tablet allow", "Tablets, phones and computers: allow a device"));
assert.equal(fuzzy("tablet sound", "Tablets, phones and computers"), 0, "every word must be found");
assert.equal(fuzzy("ip", "Shipping"), 0, "two letters only match a word start");
assert.equal(fuzzy("zzzz", "Language"), 0);
assert.ok(fuzzy("sp", "Spotify"), "two letters match a word start");
assert.ok(fuzzy("ai", "Assistant AI") > fuzzy("ai", "Les aiguilles"), "a whole two letter word beats a word start");
assert.equal(fuzzy("a", "Les aiguilles"), 0, "one letter only matches a whole word");
assert.equal(fuzzy("dé", "Écran de veille"), 0, "short words keep their accents");
assert.ok(fuzzy("de", "Écran de veille"));
assert.ok(fuzzy("cpu", "CPU usage"), "three letters match a word start");
assert.equal(fuzzy("son", "Maison"), 0, "four letters or less never match inside a word");
assert.equal(fuzzy("vile", "Ville"), 0, "no typo under five letters");
assert.ok(fuzzy("veile", "Écran de veille"), "a typo from five letters");
assert.equal(fuzzy("veile", "Écran de veille", false), 0);
for (const q of ["filre", "filtr", "fitlre", "filtte", "filttre"]) assert.ok(fuzzy(q, "Activer ou couper un filtre"), `${q} finds filtre`);
assert.ok(fuzzy("volmue", "Volume"), "two letters swapped are one typo");
assert.ok(fuzzy("filtrse", "Filtres") && fuzzy("enrgistremnt", "Enregistrement"), "two typos in a long word");
assert.ok(fuzzy("activr filtr", "Activer ou couper un filtre"), "a typo in each word");
const ville = rank("ville", [
	{ name: "Ville", text: "Ville Météo" },
	{ name: "Veille", text: "Veille écran" },
]);
assert.deepEqual(
	ville.map((x) => x.name),
	["Ville"],
	"a typo match hides behind an exact one"
);
assert.deepEqual(
	rank("veile", [{ name: "Veille", text: "Veille" }]).map((x) => x.name),
	["Veille"]
);

const port = rank("port", [
	{ name: "Les alertes Claude portent sur", text: "Les alertes Claude portent sur" },
	{ name: "Réglages réseau", text: "Réglages réseau ip port" },
]);
assert.equal(port[0].name, "Réglages réseau", "a whole word beats the start of a longer one");
const save = rank("enregistrer", [
	{ name: "Spotify", text: "Spotify enregistrer", off: true },
	{ name: "OBS", text: "OBS enregistrer" },
]);
assert.equal(save[0].name, "OBS", "turned-off items come after at equal relevance");
const city = rank("changer la ville", [
	{ name: "Ville", text: "Ville Météo" },
	{ name: "Langue", text: "Langue" },
]);
assert.deepEqual(
	city.map((x) => x.name),
	["Ville"],
	"words nothing has are dropped when nothing is left"
);
assert.deepEqual(rank("changer la ville", [{ name: "Langue", text: "Langue" }]), [], "no word found stays empty");

for (const q of ["openrgb", "open rgb", "OpenRGB", "open-rgb", "opnrgb", "openrbg", "open rgb profile"])
	assert.ok(fuzzy(q, "Lights OpenRGB profile"), `${q} finds what covers OpenRGB`);
assert.ok(fuzzy("homeassistant", "Home Assistant"), "a name written without its space");
assert.equal(fuzzy("open zzz", "OpenRGB"), 0, "joining words still needs every one of them");

const began = performance.now();
assert.ok(fuzzy("light ".repeat(40), "Lights light"));
assert.ok(performance.now() - began < 1000, "a pasted sentence never freezes the search");

console.log("search ok");
