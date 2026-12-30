// A widget from a share, made as harmless as DashHub makes pasted shared code (apps/server/dashhub/dashboard/widget_code.py check()),
// then stricter still for a preview: Custom HTML runs shared with no origin allowed, no WebRTC and no actions.
const DROP = ["id", "x", "y", "machine", "review", "off", "shared", "allow", "share", "grants", "refused"];
const COLORS = ["bg", "textColor", "iconColor", "bgOn", "textColorOn", "iconColorOn", "accent"];
const COLOR = /^[#\w\s.,%()/+-]{1,80}$/;
const FETCHES = /(url|image|image-set|src|var)\s*\(/i;
const GESTURES = ["actions", "holdActions", "doubleActions", "leftActions", "rightActions"];

type Item = Record<string, any>;
const isItem = (v: unknown): v is Item => !!v && typeof v === "object" && !Array.isArray(v);
const items = (v: unknown) => (Array.isArray(v) ? v.filter(isItem) : []);

// The Hub draws a list row by row and again at every tick, on the thread of the page around the frame: 40,000 time zones freeze that page.
const MAX_LIST = 50;
const MAX_TEXT = 2000;
function shorten(node: any) {
	if (Array.isArray(node)) node.length = Math.min(node.length, MAX_LIST);
	for (const [key, v] of Object.entries(node)) {
		if (typeof v === "string" && key !== "html") node[key] = v.slice(0, MAX_TEXT);
		else if (v && typeof v === "object") shorten(v);
	}
}

const safe = (v: unknown) => typeof v === "string" && COLOR.test(v) && !FETCHES.test(v);

function safeColors(item: Item) {
	const held: [unknown, string[]][] = [
		[item, COLORS],
		...items(item.looks).map((l): [unknown, string[]] => [l.style, COLORS]),
		...items(item.rules).map((r): [unknown, string[]] => [r, ["color"]]),
	];
	for (const [holder, keys] of held) {
		if (!isItem(holder)) continue;
		for (const key of keys) if (key in holder && !safe(holder[key])) delete holder[key];
	}
	if (Array.isArray(item.palette)) item.palette = item.palette.filter(safe);
	for (const key of ["colors", "steps"]) if (key in item) item[key] = items(item[key]).filter((row) => safe(row.color));
}

/** The widget to preview, or null when it is not one. A web page widget is not previewed: it would load someone's address on the site. */
// Custom HTML is previewed only where `code` says so. No frame can bound what a script costs, and a looping one freezes the page around it.
export function untrusted(raw: unknown, code = false): Item | null {
	if (!isItem(raw) || typeof raw.type !== "string" || raw.type === "dial") return null;
	const widget: Item = structuredClone(raw);
	shorten(widget);
	const kids = widget.children;
	delete widget.children;
	if (widget.type === "stack") widget.children = items(kids).filter((c) => typeof c.type === "string" && c.type !== "stack" && c.type !== "dial");
	const all = [widget, ...(widget.children ?? [])];
	if (all.some((item) => item.type === "web" || (!code && item.type === "html"))) return null;
	for (const key of ["w", "h"]) widget[key] = Number.isInteger(widget[key]) ? Math.min(Math.max(widget[key], 1), 24) : 2;
	all.forEach((item, i) => {
		if (item !== widget) delete item.children;
		for (const key of DROP) delete item[key];
		item.id = `preview-${i}`;
		safeColors(item);
		if (item.type === "html") {
			for (const key of GESTURES) delete item[key];
			item.shared = true;
			item.anyway = true;
		}
	});
	return widget;
}

export const extensionsOf = (widget: Item) =>
	new Set<string>([widget, ...(widget.children ?? [])].map((item) => item.type.split(".")[0]).map((id) => (id === "steam" ? "games" : id)));
