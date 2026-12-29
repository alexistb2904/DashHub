// What the code of a Custom HTML widget declares in <script type="application/json" id="dashhub">. That block is plain data the
// browser never runs, and it is read here as text: anything malformed is dropped field by field, nothing throws.
import { lang } from "../core/lang.ts";
import type { Action } from "../core/store";

export type SettingType = "text" | "number" | "bool" | "select" | "color" | "path";
export type HtmlSetting = { key: string; label: string; type: SettingType; default: unknown; min?: number; max?: number; step?: number; options?: [string, string][] };
export type HtmlManifest = { actions: Action[]; settings: HtmlSetting[]; permissions: string[]; requires: string[]; os: System[]; summary: string; tags: string[] };

const MAX_ACTIONS = 32;
const MAX_SETTINGS = 24;
const MAX_OPTIONS = 50;
const MAX_NEEDS = 10;
export const EXTENSION = /^[a-z][a-z0-9_]{1,39}$/;
const KEY = /^[a-z][a-z0-9_]{0,31}$/i;
const PATH = /^[a-z_][\w-]*(?:\.[\w%-]+)*$/i;
const TYPES: SettingType[] = ["text", "number", "bool", "select", "color", "path"];
// What shared code may ask its owner for. An entry that is not listed here grants nothing and is dropped.
const PERMISSIONS = ["webrtc"];
const OPENER = /<script\b([^>]{0,300})>/gi;

const attr = (attrs: string, name: string) => {
	const m = new RegExp(`(?:^|\\s)${name}\\s*=\\s*(?:"([^"]*)"|'([^']*)'|([^\\s"'>]+))`, "i").exec(attrs);
	return m ? (m[1] ?? m[2] ?? m[3]).trim() : undefined;
};
const isManifest = (attrs: string) => attr(attrs, "id") === "dashhub" && attr(attrs, "type")?.toLowerCase() === "application/json";
// Linear on purpose: a lazy match of every <script ... </script> pair is quadratic on code with many openers and no closer.
function manifestBlock(code: string): { start: number; end: number; body: string } | undefined {
	for (const m of code.matchAll(OPENER)) {
		if (!isManifest(m[1])) continue;
		const from = m.index! + m[0].length;
		const close = /<\/script\s*>/gi;
		close.lastIndex = from;
		const c = close.exec(code);
		return c ? { start: m.index!, end: c.index + c[0].length, body: code.slice(from, c.index) } : undefined;
	}
}
const isObject = (v: unknown): v is Record<string, any> => !!v && typeof v === "object" && !Array.isArray(v);
const finite = (v: unknown): v is number => typeof v === "number" && Number.isFinite(v);
const text = (v: unknown, max: number) => (typeof v === "string" ? v.slice(0, max) : undefined);

type Words = (v: unknown) => unknown;

function option(o: unknown, say: Words): [string, string] | undefined {
	if (typeof o === "string") return [o.slice(0, 500), text(say(o), 60)!];
	if (Array.isArray(o) && typeof o[0] === "string") return [o[0].slice(0, 500), text(say(typeof o[1] === "string" ? o[1] : o[0]), 60)!];
}

function setting(s: unknown, say: Words): HtmlSetting | undefined {
	if (!isObject(s) || typeof s.key !== "string" || !KEY.test(s.key) || !TYPES.includes(s.type)) return;
	const out: HtmlSetting = { key: s.key, label: (text(say(s.label), 60) ?? "").trim() || s.key, type: s.type, default: undefined };
	if (s.type === "number") for (const k of ["min", "max", "step"] as const) if (finite(s[k])) out[k] = s[k];
	if (s.type === "select") {
		const options = (Array.isArray(s.options) ? s.options : []).map((o: unknown) => option(o, say)).filter((o): o is [string, string] => !!o);
		out.options = options.filter(([v], i) => options.findIndex(([x]) => x === v) === i).slice(0, MAX_OPTIONS);
		if (!out.options.length) return;
	}
	out.default = fit(out, s.default) ?? fit(out, undefined, true);
	return out;
}

function fit(s: HtmlSetting, v: unknown, fallback = false): unknown {
	switch (s.type) {
		case "number": {
			const n = finite(v) ? v : fallback ? (s.min ?? 0) : undefined;
			return n === undefined ? undefined : Math.min(s.max ?? Infinity, Math.max(s.min ?? -Infinity, n));
		}
		case "bool":
			return typeof v === "boolean" ? v : fallback ? false : undefined;
		case "select":
			return s.options!.some(([x]) => x === v) ? v : fallback ? s.options![0][0] : undefined;
		case "path":
			return typeof v === "string" && v.length <= 200 && PATH.test(v) ? v : fallback ? "" : undefined;
		case "color":
			return typeof v === "string" && v && v.length <= 80 ? v : fallback ? "" : undefined;
		default:
			return typeof v === "string" ? v.slice(0, 500) : fallback ? "" : undefined;
	}
}

export const SYSTEMS = { windows: "Windows", macos: "macOS", linux: "Linux" };
export type System = keyof typeof SYSTEMS;
const ALL = Object.keys(SYSTEMS) as System[];
const listedSystems = (v: unknown) => (Array.isArray(v) ? ALL.filter((s) => v.includes(s)) : []);

export const listedNeeds = (v: unknown): string[] => (Array.isArray(v) ? [...new Set(v.filter((x): x is string => typeof x === "string" && EXTENSION.test(x)))].slice(0, MAX_NEEDS) : []);

export function readManifest(code: string): HtmlManifest {
	const out: HtmlManifest = { actions: [], settings: [], permissions: [], requires: [], os: [], summary: "", tags: [] };
	const block = manifestBlock(code);
	let data: unknown;
	try {
		data = block && JSON.parse(block.body);
	} catch {
		return out;
	}
	if (!isObject(data)) return out;
	// `translations` holds, per language, the labels and notes of the block by the text they replace.
	const words = isObject(data.translations) && isObject(data.translations[lang.value]) ? data.translations[lang.value] : {};
	const say: Words = (v) => (typeof v === "string" && Object.hasOwn(words, v) && typeof words[v] === "string" ? words[v] : v);
	if (Array.isArray(data.actions))
		out.actions = data.actions
			.filter((a: unknown): a is Action => isObject(a) && typeof a.do === "string" && /^[\w-]+(?:\.[\w-]+)+$/.test(a.do) && a.do.length <= 80)
			.slice(0, MAX_ACTIONS)
			.map(({ off, review, note, ...a }: Action) => (typeof note === "string" && note.trim() ? { ...a, note: text(say(note), 200) } : a));
	if (Array.isArray(data.permissions)) out.permissions = PERMISSIONS.filter((p) => data.permissions.includes(p));
	out.requires = listedNeeds(data.requires);
	out.os = listedSystems(data.os);
	out.summary = (text(data.summary, 200) ?? "").trim();
	out.tags = Array.isArray(data.tags) ? data.tags.filter((x: unknown): x is string => typeof x === "string").slice(0, 8) : [];
	if (Array.isArray(data.settings)) {
		const seen = new Set<string>();
		for (const s of data.settings) {
			const one = setting(s, say);
			if (one && !seen.has(one.key.toLowerCase()) && out.settings.length < MAX_SETTINGS) {
				seen.add(one.key.toLowerCase());
				out.settings.push(one);
			}
		}
	}
	return out;
}

export function settingValues(settings: HtmlSetting[], saved: unknown): Record<string, unknown> {
	const own = isObject(saved) ? saved : {};
	return Object.fromEntries(settings.map((s) => [s.key, fit(s, own[s.key]) ?? s.default]));
}

// A name the code writes in quotes, such as s["media.title"], is shared as if it were listed: the owner wrote both.
export const namedIn = (code: string) => [...code.matchAll(/["'`]([a-z_][\w-]*(?:\.[\w%-]+)+)["'`]/gi)].map((m) => m[1]);

const strings = (v: unknown) => (Array.isArray(v) ? v.filter((x): x is string => typeof x === "string" && x !== "") : []);

export function sharedPaths(w: Record<string, unknown>) {
	const code = typeof w.html === "string" ? w.html : "";
	const listed = [...new Set(strings(w.paths))];
	const { settings } = readManifest(code);
	const values = settingValues(settings, w.settings);
	const picked = settings.filter((s) => s.type === "path").map((s) => values[s.key] as string);
	// The names in the block itself are action ids and settings, not variables.
	const block = manifestBlock(code);
	const rest = block ? code.slice(0, block.start) + code.slice(block.end) : code;
	const found = [...new Set([...namedIn(rest), ...picked])].filter((p) => p && !listed.includes(p));
	const held = new Set(strings(w.denied));
	const all = [...listed, ...found];
	return { shared: all.filter((p) => !held.has(p)), listed, found, denied: all.filter((p) => held.has(p)) };
}

/** The extensions the widget can't work without: those its code declares and those picked in its settings. */
export const neededBy = (w: Record<string, unknown>) => [...new Set([...readManifest(typeof w.html === "string" ? w.html : "").requires, ...listedNeeds(w.needs)])];

/** The systems it works on. What its settings say wins over its code, and naming none means all of them. */
export function systemsOf(w: Record<string, unknown>) {
	const picked = listedSystems(w.os);
	const list = picked.length ? picked : readManifest(typeof w.html === "string" ? w.html : "").os;
	return list.length ? list : ALL;
}

/** The system of the PC when the widget doesn't work on it. An unknown one rules nothing out. */
export function wrongSystem(w: Record<string, unknown>, platform: unknown) {
	const now: System | undefined = platform === "win32" ? "windows" : platform === "darwin" ? "macos" : platform === "linux" ? "linux" : undefined;
	return now && !systemsOf(w).includes(now) ? now : undefined;
}

export const systemNames = (list: System[]) => list.map((s) => SYSTEMS[s]).join(", ");

/** The extensions behind the variables it reads and the actions it runs. Only a hint: a page may read one without needing it. */
export function usedBy(w: Record<string, unknown>) {
	const actions = JSON.stringify([readManifest(typeof w.html === "string" ? w.html : "").actions, w.actions ?? []]);
	return [...new Set([...sharedPaths(w).shared.map((p) => p.split(".")[0]), ...[...actions.matchAll(/"do":"([\w-]+)\./g)].map((m) => m[1])])];
}

// The owner's answer about a permission lasts only while the code still asks for it.
export function keptAnswers(old: Record<string, unknown>, html: string): Record<string, string[]> {
	const asks = readManifest(html).permissions;
	return Object.fromEntries(["grants", "refused"].map((key) => [key, strings(old[key]).filter((p) => asks.includes(p))] as const).filter(([, list]) => list.length));
}

export function newlyShared(old: Record<string, unknown>, next: Record<string, unknown>) {
	const had = new Set(sharedPaths(old).shared);
	return sharedPaths(next).shared.filter((p) => !had.has(p));
}
