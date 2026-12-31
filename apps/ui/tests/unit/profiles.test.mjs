import assert from "node:assert/strict";
import { testAll } from "../../src/core/logic.ts";
import {
	activeProfile,
	dotsSide,
	eligible,
	follow,
	followAll,
	lingering,
	landingPage,
	navOf,
	pagesOf,
	profileWith,
	pick,
	restoreChoice,
	START,
	switchProfile,
} from "../../src/core/profiles.ts";

const profiles = [
	{ id: "stream", name: "Stream", icon: "video", pages: ["p2"], apps: ["obs64.exe"] },
	{ id: "code", name: "Code", icon: "terminal", pages: ["p3"], apps: ["code.exe"] },
];
const fullscreen = { ...profiles[0], id: "fullscreen", trigger: "fullscreen" };
const launch = { ...profiles[1], id: "launch", apps: ["Visual Studio Code.app"], trigger: "launch" };
const manual = { ...profiles[1], id: "manual", trigger: "manual" };
const all = [...profiles, fullscreen, launch, manual];
const apply = (app, now = START, full = false, started = [], busy = false) => follow(all, { app, fullscreen: full, started }, now, busy);
const active = (choice) => activeProfile(all, choice);
assert.equal(activeProfile(profiles, START, "code"), "code");
assert.equal(activeProfile(profiles, pick(START, null), "code"), null);
assert.equal(activeProfile(profiles, pick(START, "gone"), "code"), "code");

assert.equal(active(apply("Code.exe")), "code");
assert.equal(active(apply("obs64")), "stream");
assert.equal(active(apply("OBS64.EXE", START, true)), "fullscreen");
assert.equal(active(apply("obs64", apply("obs64", START, true))), "stream");
const onlyFull = (app, fullscreen, now = START) => follow([fullscreenProfile], { app, fullscreen, started: [] }, now, false);
const fullscreenProfile = { ...fullscreen, apps: ["OBS.app"] };
assert.equal(onlyFull("obs", false), START);
const inFull = onlyFull("obs", true);
assert.equal(inFull.automatic, "fullscreen");
assert.equal(onlyFull("obs", undefined, inFull), inFull);
assert.equal(onlyFull("obs", false, inFull).automatic, undefined);
const game = { id: "game", name: "Game", icon: "app", pages: [], apps: [], anyFullscreen: true, exclude: ["Chrome.exe"] };
const games = (app, fullscreen, now = START, list = [...profiles, game]) => follow(list, { app, fullscreen, started: [] }, now, false);
const playing = games("eldenring.exe", true);
assert.equal(playing.automatic, "game");
assert.equal(games("chrome", true).automatic, undefined);
assert.equal(games("code.exe", true).automatic, "code");
assert.equal(games("eldenring.exe", undefined, playing), playing);
assert.equal(games("eldenring.exe", false, playing).automatic, undefined);
assert.equal(games("explorer.exe", false, playing).automatic, undefined);
assert.equal(games("eldenring.exe", true, START, [{ ...game, trigger: "manual" }]), START);
assert.equal(active(apply("C:\\Program Files\\obs64.exe")), "stream");
assert.equal(active(apply("finder", apply("obs64.exe", pick(START, "code")))), "code");
assert.equal(active(apply("", apply("obs64.exe", pick(START, "code")))), "stream");
assert.equal(follow([manual], { app: "code", fullscreen: true, started: ["code"] }, START, false), START);
assert.equal(active(apply("Visual Studio Code")), null);
const opened = apply("finder", START, false, ["visual studio code"]);
assert.equal(active(opened), "launch");
assert.equal(active(apply("finder", apply("obs64", opened))), "launch");
assert.equal(active(apply("obs64", apply("obs64", START, false, ["Visual Studio Code.app"]))), "launch");
assert.equal(active(apply("code.exe", { ...START, follow: false })), null);
const locked = { ...pick(START, "code"), locked: true };
assert.equal(apply("obs64.exe", locked), locked);
assert.equal(apply("obs64.exe", START, false, ["Visual Studio Code.app"], true), START);
const picked = pick(apply("obs64"), "code", { app: "obs64", fullscreen: false });
assert.equal(apply("obs64.exe", picked), picked);
assert.equal(active(apply("obs64", apply("finder", picked))), "stream");
assert.equal(restoreChoice({ follow: false, auto: true, active: "stream", previous: "code" }).active, "code");
assert.equal(restoreChoice({ follow: false, locked: true, auto: true, active: "stream", previous: "code" }).active, "stream");
assert.equal(restoreChoice({ follow: false }).follow, true);
assert.equal(restoreChoice({ version: 2, follow: false }).follow, false);

const pages = [{ id: "p1" }, { id: "p2" }, { id: "p3" }];
assert.deepEqual(
	pagesOf(pages, profiles, "stream").map((p) => p.id),
	["p2"]
);
assert.equal(pagesOf(pages, profiles, null).length, 3);
assert.equal(pagesOf(pages, [{ ...profiles[0], pages: [] }], "stream").length, 3);
assert.equal(pagesOf(pages, profiles, "gone").length, 3);
const home = [{ id: "home" }, { id: "obs" }, { id: "tools" }];
const shared = [
	{ ...profiles[0], pages: ["obs", "tools", "home"] },
	{ ...profiles[1], pages: ["home", "tools"] },
];
assert.equal(landingPage(home, shared, "stream"), 1);
assert.equal(
	landingPage(
		home.filter((p) => p.id !== "obs"),
		shared,
		"code"
	),
	0
);
assert.equal(landingPage(home.slice(0, 2), [{ ...profiles[0], pages: ["gone", "obs"] }], "stream"), 1);
assert.equal(landingPage(home, shared, null), 0);
console.log("profiles: ok");

const cockpit = { ...fullscreen, id: "cockpit", bar: "button", side: "top" };
assert.equal(navOf({}).bar, "show");
assert.equal(navOf({ handheld: true }).bar, "swipe", "a phone hides it by default");
assert.equal(navOf({ theme: { bar: "show" }, handheld: true }).bar, "show", "unless Appearance says otherwise");
assert.deepEqual(
	navOf({ profile: cockpit, theme: { bar: "show", side: "left" }, look: { bar: "swipe", side: "right", nav: "slim" } }),
	{ bar: "button", side: "top", slim: true, dots: true, size: 48, dotsAt: undefined, swipe: undefined },
	"a profile goes before Appearance and the theme"
);
assert.equal(navOf({ theme: { side: "bottom" }, look: { bar: "swipe", side: "right" } }).side, "bottom");
assert.equal(navOf({ screen: { bar: "show" }, profile: cockpit, handheld: true }).bar, "show", "a screen set to keep its navigation keeps it, phone or not");
for (const nav of ["full", "slim"])
	for (const dots of [true, false])
		for (const bar of ["show", "swipe", "button"]) {
			const got = navOf({ look: { nav, dots, bar } });
			assert.deepEqual([got.slim, got.dots, got.bar], [nav === "slim", dots, bar], "each setting stands on its own");
		}
assert.equal(navOf({ look: { dots: true }, theme: { dots: false } }).dots, false);
const dotted = (nav, side) => dotsSide(navOf({ profile: { bar: "swipe", ...nav } }), side);
assert.equal(dotted({}, "left"), "left", "without a choice the dots stay with the bar");
assert.equal(dotted({ swipe: "x" }, "left"), "bottom", "dots in a column would suggest swiping up");
assert.equal(dotted({ swipe: "y" }, "left"), "left");
assert.equal(dotted({ swipe: "y" }, "bottom"), "right");
assert.equal(dotted({ swipe: "y", dotsAt: "top" }, "left"), "top");
assert.equal(dotsSide(navOf({ profile: { bar: "show", swipe: "x" } }), "left"), "left", "a visible bar marks the page itself");

const plane = {
	id: "plane",
	name: "Cockpit",
	icon: "plane",
	pages: [],
	apps: ["flightsimulator2024.exe"],
	trigger: "fullscreen",
	only: { conds: [{ path: "flightsim.kind", op: "==", value: "airplane" }] },
};
const heli = { ...plane, id: "heli", only: { conds: [{ path: "flightsim.kind", op: "==", value: "helicopter" }] } };
const sim = (kind, now = START) =>
	follow(
		eligible([plane, heli], (only) => testAll({ flightsim: { kind } }, only.conds, only.join)),
		{ app: "FlightSimulator2024.exe", fullscreen: true, started: [] },
		now,
		false
	);
assert.equal(sim("airplane").automatic, "plane");
assert.equal(sim("helicopter", sim("airplane")).automatic, "heli", "the vehicle picks between two profiles of the same app");
assert.equal(sim(null, sim("airplane")).automatic, undefined, "no profile while the condition fails, so the screen goes back");
assert.deepEqual(
	eligible(profiles, () => false),
	profiles,
	"profiles without a condition always qualify"
);

const morning = { id: "morning", name: "Morning", icon: "clock", pages: [], apps: [], trigger: "hours", from: "00:00", to: "23:59" };
const music = { id: "music", name: "Music", icon: "music", pages: [], apps: [], trigger: "state", when: { conds: [{ path: "spotify.playing", op: "true" }] } };
const gaming = { id: "gaming", name: "Gaming", icon: "app", pages: [], apps: ["game.exe"] };
const screen = (app) => [{ id: "pc", app, started: [], changed: 0, steady: true, gone: false }];
const step = (list, app, now) => followAll(list, screen(app), "pc", now, false);
let handover = step([morning], "", START);
assert.equal(handover.automatic, "morning");
handover = step([music], "", handover);
assert.equal(handover.automatic, "music", "a timed profile that ends hands over to one that still holds");
assert.equal(step([], "", handover).automatic, undefined);
assert.equal(step([morning, music], "", step([morning], "", START)).automatic, "music", "a state goes before the hours, whatever their order");
assert.deepEqual(
	eligible([music], () => false),
	[]
);
assert.deepEqual(
	eligible([{ ...music, when: undefined }], () => true),
	[],
	"a state profile with no condition never shows"
);
let back = step([music, gaming], "", START);
back = step([music, gaming], "game.exe", back);
assert.equal(back.automatic, "gaming");
assert.equal(step([music, gaming], "notepad.exe", back).automatic, "music", "a state that still holds comes back after the app");
const chosen = pick(step([music], "", START), "code");
assert.equal(step([music], "notepad.exe", chosen).automatic, undefined, "a profile chosen by hand stays");

const heldAt = new Map();
const at = (on, ms, p = music) => eligible([p], () => on, lingering(heldAt, ms)).length === 1;
assert.equal(at(false, 0), false, "a state that never held does not show");
assert.equal(at(true, 1000), true);
assert.equal(at(false, 5900), true, "a state that flickers off keeps its profile for the hold");
assert.equal(at(false, 6000), false);
assert.equal(at(true, 7000, { ...music, hold: 0 }) && at(false, 7001, { ...music, hold: 0 }), false, "a hold of 0 leaves at once");
const turned = switchProfile(START, "code", true, null);
assert.equal(activeProfile(profiles, turned, "stream"), "code", "an automation turns a profile on");
assert.equal(switchProfile(turned, "stream", false, "code"), turned, "turning off a profile not shown changes nothing");
assert.equal(activeProfile(profiles, switchProfile(turned, "code", false, "code"), "stream"), "stream", "turned off, the default profile comes back");
assert.equal(switchProfile(turned, "code", false, "code").follow, true);
const front = { app: "Discord.exe", fullscreen: false };
const chat = [{ id: "chat", name: "Chat", pages: ["c"], apps: ["discord.exe"] }, ...profiles];
const from = follow(chat, { ...front, started: [] }, START, false);
assert.equal(activeProfile(chat, from), "chat");
let sent = switchProfile(from, "code", true, "chat", front);
sent = follow(chat, { ...front, started: [] }, sent, false);
assert.equal(activeProfile(chat, sent), "code", "the app already in front does not take the screen back");
sent = follow(chat, { app: "notepad.exe", started: [] }, sent, false);
assert.equal(activeProfile(chat, sent), "code");
assert.equal(activeProfile(chat, follow(chat, { ...front, started: [] }, sent, false)), "chat", "it does once it comes back");
const left = follow(chat, { ...front, started: [] }, switchProfile(from, "chat", false, "chat", front), false);
assert.equal(activeProfile(chat, left, "code"), "code", "nor does it bring back the profile just turned off");
assert.equal(profileWith(chat, "c", "code"), "chat");
assert.equal(
	profileWith(
		[
			{ id: "a", pages: ["x"] },
			{ id: "b", pages: ["x"] },
		],
		"x",
		"b"
	),
	"b",
	"the usual profile goes first"
);
assert.equal(profileWith(chat, "nowhere"), null);
const pinnedOn = { ...turned, locked: true };
assert.equal(switchProfile(pinnedOn, "stream", true, "code"), pinnedOn, "a locked screen ignores automations");
const auto = apply("obs64");
assert.equal(activeProfile(all, switchProfile(auto, "stream", false, "stream")), null, "an automatic profile turned off gives way");
