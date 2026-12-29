/** `desk` is the background of the editor, when it differs from the one of the screens. */
export type Palette = { ground: string; tile: string; text: string; desk?: string };
export const SIDES = ["left", "right", "top", "bottom"] as const;
export type Side = (typeof SIDES)[number];
/** The navigation bar: always there, behind a swipe from the edge, or behind a button. */
export const BARS = ["show", "swipe", "button"] as const;
export type Bar = (typeof BARS)[number];
/** The settings of the navigation bar. A screen, a profile, Appearance and a theme can each have theirs. `dots` marks the page on screen with a dot, `dotsAt` is the edge the dots sit on, `swipe` is the way the pages follow each other: side by side (x) or one under the other (y). */
export type Nav = { bar?: Bar; side?: Side; nav?: "full" | "slim"; dots?: boolean; dotsAt?: Side; swipe?: "x" | "y" };
export const NAV = ["bar", "side", "nav", "dots", "dotsAt", "swipe"] as const;
export type Look = Nav & {
	dashhub_theme: 1;
	id: string;
	name: string;
	author?: string;
	accent: string;
	editor?: string;
	dark?: Palette;
	light?: Palette;
	font?: string;
	fontFile?: string;
	fontName?: string;
	radius?: number;
	blur?: number;
	opacity?: number;
	/** The page has no background: whatever is behind DashHub shows, such as the scene of a stream. */
	clear?: true;
	keys?: "badge";
	/** The accent keeps its own lightness, where it is otherwise held dark under light text. */
	vivid?: true;
	/** The colours are worn exactly as they are, even where they make the screens hard to read. */
	exact?: true;
	css?: string;
	share?: { slug: string; revision: number };
};
export type Theme = Nav & {
	accent: string;
	mode?: "light" | "hours" | "sun" | "system";
	from?: string;
	to?: string;
	image?: string;
	dim?: number;
	look?: Look;
	previous?: Nav & { look?: Look; accent: string; css?: string };
	auto?: "photo" | "music";
	css?: string;
	cssOff?: boolean;
};
export type Sky = { rise?: number; set?: number };

const minutes = (hhmm: string | undefined, fallback: number) => {
	const m = /^(\d\d):(\d\d)$/.exec(hhmm ?? "");
	return m ? Number(m[1]) * 60 + Number(m[2]) : fallback;
};

// Whether the light theme shows at this moment. "sun" falls back to the hours when the weather gives no sunrise.
export function lightAt(theme: Theme | undefined, date: Date, sky?: Sky, system = false) {
	if (!theme?.mode) return false;
	if (theme.mode === "light") return true;
	if (theme.mode === "system") return system;
	if (theme.mode === "sun" && sky?.rise && sky.set) {
		const at = date.getTime() / 1000;
		return at >= sky.rise && at < sky.set;
	}
	const from = minutes(theme.from, 9 * 60),
		to = minutes(theme.to, 18 * 60),
		at = date.getHours() * 60 + date.getMinutes();
	return from <= to ? at >= from && at < to : at >= from || at < to;
}

export const LOOK_VERSION = 1;
export const LOOK_BYTES = 64 * 1024;
export const FONT_FILE = /^[0-9a-f]{24}\.(?:woff2|woff|ttf|otf)$/;
export const FONTS: Record<string, string> = {
	sans: "",
	rounded: `ui-rounded, "SF Pro Rounded", Nunito, "Varela Round", Quicksand, "Segoe UI Variable Display", system-ui, sans-serif`,
	serif: `"Iowan Old Style", "Palatino Linotype", Palatino, "Book Antiqua", Georgia, ui-serif, serif`,
	mono: `ui-monospace, "Cascadia Code", "JetBrains Mono", "SF Mono", Menlo, Consolas, monospace`,
	condensed: `Bahnschrift, "Roboto Condensed", "Arial Narrow", sans-serif-condensed, system-ui, sans-serif`,
};
const DEFAULT_FONT = `"Google Sans", "Segoe UI Variable Text", "Segoe UI", Roboto, system-ui, sans-serif`;
const listed = (look?: Look) => (!look?.font ? "" : Object.hasOwn(FONTS, look.font) ? FONTS[look.font] : `"${look.font}", ${DEFAULT_FONT}`);
const faceName = (file: string) => `dashhub-${file.slice(0, 12)}`;
export const fontOf = (look?: Look) => (look?.fontFile ? `"${faceName(look.fontFile)}", ${listed(look) || DEFAULT_FONT}` : listed(look));
// The font file a theme brings, served with the photos. A screen only downloads it when the theme uses it.
export const fontFace = (look?: Look) =>
	look?.fontFile ? `@font-face{font-family:"${faceName(look.fontFile)}";src:url("/photos/${look.fontFile}");font-display:swap}` : "";

function color(v: unknown) {
	if (typeof v !== "string") return undefined;
	const m = /^#([0-9a-f]{3}|[0-9a-f]{6})$/i.exec(v.trim());
	if (!m) return undefined;
	const h = m[1].toLowerCase();
	return "#" + (h.length === 3 ? [...h].map((c) => c + c).join("") : h);
}

// A colour of a shared widget or profile lands in a tile's style, where url() would call another site: such a value is no colour.
export const plainColor = (color: unknown) => (typeof color === "string" && !/["'\\]|url\s*\(/i.test(color) ? color : undefined);

const number = (v: unknown, min: number, max: number) => (typeof v === "number" && Number.isFinite(v) ? Math.min(max, Math.max(min, v)) : undefined);

export const slug = (text: string) =>
	text
		.normalize("NFKD")
		.toLowerCase()
		.replace(/[^a-z0-9]+/g, "-")
		.replace(/^-|-$/g, "")
		.slice(0, 40) || "theme";

function palette(v: any): Palette | undefined | null {
	if (v === undefined) return undefined;
	const p = { ground: color(v?.ground), tile: color(v?.tile), text: color(v?.text) };
	const desk = color(v?.desk);
	return p.ground && p.tile && p.text ? ({ ...p, ...(desk ? { desk } : {}) } as Palette) : null;
}

export function readLook(raw: unknown): Look | string {
	if (!raw || typeof raw !== "object" || Array.isArray(raw)) return "settings.theme_error_not_theme";
	const v = raw as any;
	if (typeof v.dashhub_theme !== "number") return "settings.theme_error_not_theme";
	if (v.dashhub_theme > LOOK_VERSION) return "settings.theme_error_newer";
	const name = typeof v.name === "string" ? v.name.trim().slice(0, 40) : "";
	const accent = color(v.accent);
	if (!name) return "settings.theme_error_name";
	if (!accent) return "settings.theme_error_color";
	const dark = palette(v.dark),
		light = palette(v.light);
	if (dark === null || light === null) return "settings.theme_error_color";
	const look: Look = { dashhub_theme: 1, id: typeof v.id === "string" && /^[a-z0-9-]{1,40}$/.test(v.id) ? v.id : slug(name), name, accent };
	if (typeof v.author === "string" && v.author.trim()) look.author = v.author.trim().slice(0, 40);
	const editor = color(v.editor);
	if (editor) look.editor = editor;
	if (dark) look.dark = dark;
	if (light) look.light = light;
	if (typeof v.font === "string" && (Object.hasOwn(FONTS, v.font) || /^[\p{L}\p{N} -]{1,40}$/u.test(v.font.trim()))) {
		if (v.font.trim() && v.font !== "sans") look.font = v.font.trim();
	}
	const radius = number(v.radius, 0, 28),
		blur = number(v.blur, 0, 24),
		opacity = number(v.opacity, 0, 1);
	if (typeof v.fontFile === "string" && FONT_FILE.test(v.fontFile)) {
		look.fontFile = v.fontFile;
		look.fontName = typeof v.fontName === "string" && v.fontName.trim() ? v.fontName.trim().slice(0, 40) : look.fontFile;
	}
	if (radius !== undefined) look.radius = Math.round(radius);
	if (blur) look.blur = Math.round(blur);
	if (opacity !== undefined && opacity < 1) look.opacity = Math.round(opacity * 100) / 100;
	if (v.nav === "slim") look.nav = "slim";
	if (BARS.includes(v.bar as Bar)) look.bar = v.bar as Bar;
	if (SIDES.includes(v.side as Side)) look.side = v.side as Side;
	if (typeof v.dots === "boolean") look.dots = v.dots;
	if (SIDES.includes(v.dotsAt as Side)) look.dotsAt = v.dotsAt as Side;
	if (v.swipe === "x" || v.swipe === "y") look.swipe = v.swipe;
	if (v.keys === "badge") look.keys = "badge";
	if (v.vivid === true) look.vivid = true;
	if (v.exact === true) look.exact = true;
	if (v.clear === true) look.clear = true;
	const css = typeof v.css === "string" ? themeCss(v.css) : "";
	if (css) look.css = css;
	return look;
}

export const asLook = (raw: unknown) => {
	const look = readLook(raw);
	return typeof look === "string" ? undefined : look;
};

const rgb = (hex: string) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16));
export const mix = (a: string, b: string, part: number) =>
	"#" +
	rgb(a)
		.map((v, i) => Math.round(v + (rgb(b)[i] - v) * part))
		.map((v) => v.toString(16).padStart(2, "0"))
		.join("");

const luminance = (hex: string) =>
	rgb(hex)
		.map((v) => ((v /= 255) <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4))
		.reduce((sum, v, i) => sum + v * [0.2126, 0.7152, 0.0722][i], 0);
export function contrast(a: string, b: string) {
	const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x);
	return (hi + 0.05) / (lo + 0.05);
}

/** `from` moved towards `to`, just far enough. */
function push(from: string, to: string, enough: (color: string) => boolean) {
	for (let i = 0; i < 20; i++) {
		const color = mix(from, to, i / 20);
		if (enough(color)) return color;
	}
	return to;
}

/** The palette, changed only where it would hide something: text that melts into its background, tiles that melt into the page. `lift` keeps the page as it is and moves the tiles. */
export function legible(p: Palette, gap = 1.06, lift = false): Palette {
	const [black, white] = ["#000000", "#ffffff"];
	let { ground, tile } = p;
	const own = luminance(p.text) < luminance(tile) ? black : white;
	const best = contrast(black, tile) > contrast(white, tile) ? black : white;
	const text = push(p.text, contrast(own, tile) >= 7 ? own : best, (c) => contrast(c, tile) >= 7);
	ground = push(ground, tile, (c) => contrast(text, c) >= Math.min(4.5, contrast(text, tile)));
	if (contrast(tile, ground) < gap) {
		const apart = (a: string, b: string) => contrast(a, b) >= gap + 0.04;
		if (!lift) ground = push(ground, luminance(text) > luminance(tile) ? black : white, (c) => apart(tile, c));
		tile = push(tile, text, (c) => apart(c, ground));
	}
	return { ...p, ground, tile, text };
}

const quiet = (p: Palette) => push(mix(p.text, p.tile, 0.28), p.text, (c) => contrast(c, p.tile) >= 4.5);

/** Its lightness in oklch, the one the accent is held in. */
function lightness(hex: string) {
	const [r, g, b] = rgb(hex).map((v) => ((v /= 255) <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4));
	return 0.2105 * Math.cbrt(0.4122 * r + 0.5363 * g + 0.0514 * b) + 0.7936 * Math.cbrt(0.2119 * r + 0.6807 * g + 0.1074 * b) - 0.0041 * Math.cbrt(0.0883 * r + 0.2817 * g + 0.63 * b);
}

/** Dark text on light tiles, whatever the mode the palette is filed under. */
const isPale = (p: Palette) => luminance(p.text) < luminance(p.tile);

/** The room the accent has to stand out on the tiles, where the stylesheet's own would melt into them. */
function accentRoom(p: Palette) {
	const l = lightness(p.tile);
	const room = (lo: number, hi: number) => ({ "--a-lo": +lo.toFixed(2), "--a-hi": +hi.toFixed(2) });
	if (!isPale(p) && l > 0.26 && l <= 0.46) return room(l + 0.1, Math.max(0.42, l + 0.1));
	const under = isPale(p) ? 0.34 : 0.2;
	return l > 0.46 && l < 0.66 ? room(l - under, l - under + 0.08) : {};
}

function tokens(p: Palette) {
	return {
		"--ground": p.ground,
		"--shell": mix(p.ground, p.tile, 0.5),
		"--tile": p.tile,
		"--raise": mix(p.tile, p.text, 0.09),
		"--line": mix(p.tile, p.text, 0.2),
		"--hover": mix(p.tile, p.text, 0.15),
		"--well": mix(p.tile, p.text, 0.04),
		"--text": p.text,
		"--text-2": quiet(p),
	};
}

/** The background of the editor. Without one of its own, only a black one is lifted. */
export const deskOf = (p: Palette) => p.desk ?? (contrast(p.ground, "#000000") < 1.03 ? mix(p.ground, p.tile, 0.6) : p.ground);

const block = (selector: string, vars: Record<string, string | number>) =>
	`${selector}{${Object.entries(vars)
		.map(([k, v]) => `${k}:${v}`)
		.join(";")}}`;

/** The colours a theme gives one surface. The editor stays readable whatever the theme says, since it is the way back from it. */
function worn(look: Look | undefined, day: boolean, editor = false) {
	const own = look?.[day ? "light" : "dark"];
	if (!own) return undefined;
	// Its panels sit side by side, without the gaps that part the tiles of a screen: they need more between them.
	if (editor) return legible({ ...own, ground: deskOf(own) }, 1.16, true);
	return look.exact ? own : legible(own);
}

/** Whether a surface ends up light. A light palette can be filed under the dark mode, and the widgets have to know. */
export function paleAt(look: Look | undefined, day: boolean, editor = false) {
	const p = worn(look, day, editor);
	return p ? isPale(p) : day;
}

/** The stylesheet a theme gives the screens. In the editor, `desk` is the mode of the editor itself, and the previews keep the one of the screens. */
export function lookSheet(look: Look | undefined, day = false, desk?: boolean) {
	if (!look) return "";
	const at = [":root", ".deck-tint"];
	const wear = (selectors: string[], mode: boolean, editor = false) => {
		const p = worn(look, mode, editor);
		const page = look.clear && !editor ? { "--page": "transparent" } : undefined;
		if (!p) return page ? block(selectors.join(","), page) : "";
		return block(selectors.map((s) => s + (isPale(p) ? "[data-light]" : "")).join(","), { ...tokens(p), ...page, ...((look.exact || look.vivid) && !editor ? {} : accentRoom(p)) });
	};
	const font = fontOf(look);
	const knobs: Record<string, string | number> = {
		...(font ? { "--t-font": font } : {}),
		...(look.radius !== undefined ? { "--t-r": `${look.radius}px`, "--t-round": +(look.radius / 14).toFixed(3) } : {}),
		...(look.opacity !== undefined ? { "--t-glass": look.opacity } : {}),
		...(look.blur ? { "--t-blur": `blur(${look.blur}px)` } : {}),
	};
	return [
		fontFace(look),
		Object.keys(knobs).length ? block(at.join(","), knobs) : "",
		...(desk === undefined ? [wear(at, day)] : [wear(at.slice(1), day), wear(at.slice(0, 1), desk, true)]),
	].join("");
}

export const customSheet = (css: string | undefined) => (css ?? "").slice(0, LOOK_BYTES).replace(/@import[^;]*;?/gi, "");
// A shared theme's CSS reaches no other site: escapes, @import, http: and https: with or without slashes, then every scheme:/ and //
// address go, whatever function names it. data: stays. A tab becomes a space, since an address may hide one between its slashes.
// Taken out until nothing is left to take: what a removal joins (ht//tps:, @im@import;port) cannot form an address again.
const OUTSIDE = /\\|@import|https?:|ftp:|\b(?!data:)[a-z][\w+.-]*:\/+|\/\//gi;
export function themeCss(css: string) {
	let out = customSheet(css).replace(/\t/g, " ");
	for (let before = ""; before !== out; ) {
		before = out;
		out = out.replace(OUTSIDE, "");
	}
	return out.trim();
}

export function pickAccent(data: ArrayLike<number>) {
	const bins = Array.from({ length: 24 }, () => ({ weight: 0, r: 0, g: 0, b: 0 }));
	for (let i = 0; i + 3 < data.length; i += 4) {
		if (data[i + 3] < 128) continue;
		const r = data[i] / 255,
			g = data[i + 1] / 255,
			b = data[i + 2] / 255;
		const max = Math.max(r, g, b),
			min = Math.min(r, g, b),
			chroma = max - min;
		if (chroma < 0.16 || max < 0.18 || min > 0.92) continue;
		const hue = max === r ? ((g - b) / chroma + 6) % 6 : max === g ? (b - r) / chroma + 2 : (r - g) / chroma + 4;
		const bin = bins[Math.floor(hue * 4) % 24];
		const weight = chroma * chroma;
		bin.weight += weight;
		bin.r += data[i] * weight;
		bin.g += data[i + 1] * weight;
		bin.b += data[i + 2] * weight;
	}
	const best = bins.reduce((a, b) => (b.weight > a.weight ? b : a));
	if (best.weight * 25 < data.length / 4) return undefined;
	return "#" + [best.r, best.g, best.b].map((v) => Math.round(v / best.weight).toString(16).padStart(2, "0")).join("");
}
