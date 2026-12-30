// The theme painted on this page: its colours, its photo, light or dark, and the two style sheets of its own. The calculations on a theme are in theme.ts.
import { computed, effect, signal } from "@preact/signals";
import { useEffect } from "preact/hooks";
import { flat, linear, RELATIVE, shift } from "./oklch";
import { ambient, deck, desktopOptions, desktopPage, editing, minute, readings, state, type Deck as DeckConfig } from "./store";
import { asLook, customSheet, lightAt, lookSheet, paleAt, pickAccent, plainColor, type Theme } from "./theme";

const LIGHT_TINTS: Record<string, string> = {
	"#2a1618": "oklch(0.87 0.05 20)",
	"#2b1c12": "oklch(0.88 0.055 60)",
	"#2a2212": "oklch(0.9 0.07 92)",
	"#14241a": "oklch(0.88 0.055 155)",
	"#112526": "oklch(0.88 0.05 200)",
	"#141f2e": "oklch(0.87 0.045 250)",
	"#1b1b33": "oklch(0.86 0.05 280)",
	"#251a30": "oklch(0.87 0.05 310)",
	"#2c1826": "oklch(0.87 0.055 350)",
	"#2a2a2d": "oklch(0.84 0.006 60)",
};

export const DEFAULT_ACCENT = "#86393f";
const ON_FILLS = new Set([DEFAULT_ACCENT, "#6b1a22", "#6b3413", "#5c4a12", "#1c5133", "#145055", "#1c3f6e", "#2f2f7a", "#4c2470", "#6b1d4d"]);

export function paint(bg: string) {
	if (!light.value) return flat(bg);
	if (bg === "#4a4a50") return flat("oklch(0.5 0.012 60)");
	if (ON_FILLS.has(bg.toLowerCase()) || /^oklch\(0\.[34]\d* 0\.11 \d+\)$/.test(bg)) {
		if (!RELATIVE) return shift(flat(bg), (l, c) => [Math.min(0.54, Math.max(0.46, l)), Math.min(c + 0.04, 0.17)]);
		return `oklch(from ${bg} clamp(var(--a-lo), l, var(--a-hi)) min(calc(c + var(--a-add)), var(--a-c)) h)`;
	}
	const old = /^oklch\(0\.[23]\d* 0\.045 (\d+)\)$/.exec(bg);
	return flat(LIGHT_TINTS[bg.toLowerCase()] ?? (old ? `oklch(0.87 0.05 ${old[1]})` : bg));
}

export function ink(picked?: string, fill = false) {
	if (!picked || !plainColor(picked)) return {};
	if (picked === "transparent") return { background: picked };
	const bg = paint(picked);
	const tone = (dark: number, light: number, c = 0.01) =>
		RELATIVE ? `oklch(from ${bg} clamp(${dark}, calc((0.56 - l) * 999), ${light}) ${c} h)` : shift(flat(bg), (l) => [l < 0.56 ? light : dark, c]);
	// `color` is set here too: the one inherited from the page was computed with the page's own text token.
	return {
		background: bg,
		"--text": tone(0.2, 0.9),
		"--text-2": tone(0.36, 0.74, 0.02),
		...(fill ? { "--on-accent": tone(0.2, 0.94), color: "var(--on-accent)" } : { color: "var(--text)" }),
	};
}

// The sides photos.py makes copies for.
const SIDES = [320, 640, 960, 1280, 1600, 1920, 2560];
// A background covers the screen either way up: its address stays the same when the screen turns, or it would blink.
// It only grows, for a window moved to a larger screen.
let longest = 0;
const screenSide = () => (longest = Math.max(longest, Math.max(screen.width, screen.height, innerWidth, innerHeight) * devicePixelRatio));

// Only a name the server gave out becomes a URL: a deck mirrored from elsewhere can hold any text there.
// Given the box it fills, in real pixels, the PC sends a copy that still covers it. A copy loses the HDR layer, so an HDR screen gets the photo itself.
export function photoUrl(name: unknown, width = 0, height = width) {
	if (typeof name !== "string" || !/^([0-9a-f]{24}|[0-9a-f]{32})\.(webp|jpg|png|gif)$/.test(name)) return undefined;
	const light = desktopPage && desktopOptions.value?.pictures === "light" ? 0.5 : 1;
	const [w, h] = [width * light, height * light].map((side) => SIDES.find((s) => s >= side));
	return `/photos/${name}${width && w && h && !matchMedia("(dynamic-range: high)").matches ? `?w=${w}&h=${h}` : ""}`;
}

/** The cover of a track. One address for all its uses, or the browser would load the same picture again. */
export const coverUrl = (media: { title: string; artist?: string | null }) => `/p/media/art?t=${encodeURIComponent(`${media.title}|${media.artist ?? ""}`)}`;

// The veil is exactly the dim the owner picked, so 0% shows the photo as is. The text shadow keeps light text readable.
// `share` is the part of the screen the box takes, across and down.
export function onPhoto(name: unknown, dim: number, share = [1, 1]) {
	const url = photoUrl(name, screenSide() * share[0], screenSide() * share[1]);
	if (!url) return {};
	const veil = `rgb(0 0 0 / ${Math.min(0.8, Math.max(0, dim)).toFixed(2)})`;
	return {
		background: `linear-gradient(${veil}, ${veil}), url("${url}") center / cover no-repeat, #171718`,
		"--on-photo": 1,
		"--text": "#f4eeeb",
		"--text-2": "#ded5d0",
		"--tile": "rgb(0 0 0 / 0.3)",
		"--raise": "rgb(255 255 255 / 0.16)",
		"--line": "rgb(255 255 255 / 0.24)",
		"--well": "rgb(0 0 0 / 0.34)",
		"--hover": "rgb(255 255 255 / 0.22)",
		color: "var(--text)",
		textShadow: "0 1px 3px rgb(0 0 0 / 0.6)",
		colorScheme: "dark",
	};
}

// A text colour the owner picked is kept as is, the secondary text is the same colour a little fainter.
export const textInk = (color?: string) =>
	color && plainColor(color) ? { "--text": color, "--text-2": RELATIVE ? `color-mix(in srgb, ${color} 72%, transparent)` : color, color } : {};

export function backdrop(theme?: Theme) {
	const url = photoUrl(theme?.image, screenSide());
	return url ? { "--photo": `url("${url}")`, "--photo-dim": theme!.dim ?? 0.3 } : undefined;
}

const lums = new Map<string, number>();

function lum(css: string) {
	let seen = lums.get(css);
	if (seen === undefined) {
		const c = document.createElement("canvas").getContext("2d")!;
		c.fillStyle = css;
		c.fillRect(0, 0, 1, 1);
		const [r, g, b] = [...c.getImageData(0, 0, 1, 1).data].slice(0, 3).map(linear);
		lums.set(css, (seen = 0.2126 * r + 0.7152 * g + 0.0722 * b));
	}
	return seen;
}

/** Black or white, whichever reads better on this colour. */
export const inkOn = (color: string) => (lum(color) > 0.3 ? "#161314" : "#ffffff");

// The accent of one tile, as picked: the tokens of styles/deck/tokens.css that follow from it are set beside it.
export const tileAccent = (color: unknown) => {
	const own = color ? plainColor(color) : undefined;
	return own ? { "--accent-raw": own, "--accent": own, "--accent-hi": own, "--tint": /^#[\da-f]{6}$/i.test(own) ? `${own}59` : own, "--on-accent": inkOn(own) } : {};
};

// A text colour the owner picked, kept only where it can be read. Under 3:1 against its surface the automatic text takes over,
// so a white label chosen at night does not vanish when the theme turns light.
export function legible(color: string | undefined, surface?: string) {
	if (!color) return undefined;
	if (surface === "transparent") return color;
	const root = getComputedStyle(document.documentElement);
	const bg = surface ? paint(surface).replace(/var\((--[\w-]+)\)/g, (_, name) => root.getPropertyValue(name)) : light.value ? "#ebe8e4" : "#171718";
	const text = lum(color),
		under = lum(bg);
	// 0.176 is the luminance of the lightness (0.56) where ink() turns the text: a label on the other side of its surface than the icon is dropped too.
	if (text > under !== under < 0.176) return undefined;
	return (Math.max(text, under) + 0.05) / (Math.min(text, under) + 0.05) >= 3 ? color : undefined;
}

// The last theme is kept on this device, so a light page does not open dark while the deck loads.
export function applyMode(mode = localStorage.getItem("dashhub.mode") ?? "") {
	document.documentElement.toggleAttribute("data-light", mode === "light");
	localStorage.setItem("dashhub.mode", mode);
	oldAccent();
}
applyMode();

export function applyAccent(color = localStorage.getItem("dashhub.accent") ?? "") {
	document.documentElement.style.setProperty("--accent-raw", color);
	if (color) localStorage.setItem("dashhub.accent", color);
	oldAccent();
}
applyAccent();

// The accent tokens of styles/deck/tokens.css, for an engine without relative colours.
function oldAccent() {
	if (RELATIVE) return;
	const root = document.documentElement,
		raw = root.style.getPropertyValue("--accent-raw") || DEFAULT_ACCENT,
		on = root.hasAttribute("data-light");
	const vivid = root.hasAttribute("data-vivid");
	if (vivid)
		root.style.setProperty(
			"--on-accent",
			shift(flat(raw), (l) => [l < 0.66 ? 1 : 0.18, 0])
		);
	else root.style.removeProperty("--on-accent");
	const accent = (l: number, c: number): [number, number] =>
		vivid ? [l, c] : on ? [Math.min(0.54, Math.max(0.46, l)), Math.min(c + 0.04, 0.17)] : [Math.min(0.42, Math.max(0.3, l)), Math.min(c, 0.14)];
	root.style.setProperty("--accent", shift(flat(raw), accent));
	root.style.setProperty(
		"--accent-hi",
		shift(flat(raw), (l, c) => {
			const [al, ac] = accent(l, c);
			return vivid ? [on ? Math.min(l, 0.48) : Math.max(l, 0.75), c] : on ? [al - 0.07, ac + 0.02] : [al + 0.33, ac + 0.03];
		})
	);
	if (on)
		root.style.setProperty(
			"--tint",
			shift(flat(raw), (l, c) => [0.72, accent(l, c)[1] * 0.75])
		);
	else root.style.removeProperty("--tint");
}

export type Appearance = { os: "Windows" | "macOS" | "Linux"; accent?: string; light?: boolean };
export const appearance = computed(() => (state.value as any).appearance as Appearance | undefined);
export const systemAccent = computed(() => (appearance.value ? appearance.value.accent : (localStorage.getItem("dashhub.system_accent") ?? undefined)));
effect(() => {
	const a = appearance.value;
	if (a?.accent) localStorage.setItem("dashhub.system_accent", a.accent);
	else if (a) localStorage.removeItem("dashhub.system_accent");
});
export const accentOf = (theme?: { accent: string }) => (theme?.accent === "system" ? (systemAccent.value ?? DEFAULT_ACCENT) : theme?.accent);
const prefersLight = matchMedia("(prefers-color-scheme: light)");
const deviceLight = signal(prefersLight.matches);
prefersLight.addEventListener("change", (e) => (deviceLight.value = e.matches));
export const systemLight = computed(() => appearance.value?.light ?? deviceLight.value);

const SAFE = new URLSearchParams(location.search).has("safe");
const flowTheme = computed(() => (state.value as any).flow_theme);
export const lookOverride = computed(() => asLook(flowTheme.value));
export const shownLook = computed(() => (editing.value ? undefined : lookOverride.value) ?? asLook(deck.value?.theme.look));
// ?safe drops the theme too: it is the way back from one that left the page unreadable.
const wornLook = computed(() => (SAFE ? undefined : shownLook.value));
/** The palette of the theme the screens wear at this moment. */
export const day = computed(() => (minute.value, lightAt(deck.value?.theme, new Date(), (readings() as any).weather?.sky, systemLight.value)));
/** Whether the screens look light, which the colours of the theme decide. */
export const light = computed(() => paleAt(wornLook.value, day.value));
// The editor wears the screens' light or dark mode. Left on the default, it keeps this computer's, so a light desktop does not open a dark editor.
const deskDay = computed(() => (deck.value?.theme.mode ? day.value : systemLight.value));
effect(() => {
	if (editing.value) applyMode(paleAt(wornLook.value, deskDay.value, true) ? "light" : "dark");
	else if (deck.value) applyMode(light.value ? "light" : "dark");
});

const lookStyle = document.head.appendChild(document.createElement("style"));
const customStyle = document.head.appendChild(document.createElement("style"));
effect(() => {
	const look = wornLook.value;
	const root = document.documentElement;
	root.toggleAttribute("data-badge-keys", look?.keys === "badge");
	root.toggleAttribute("data-vivid", !!look?.vivid);
	root.toggleAttribute("data-bare", look?.keys === "badge" && look.opacity === 0);
	const css = lookSheet(look, day.value, editing.value ? deskDay.value : undefined);
	if (lookStyle.textContent !== css) lookStyle.textContent = css;
	oldAccent();
});
effect(() => {
	const th = deck.value?.theme;
	const css = editing.value || SAFE || th?.cssOff ? "" : customSheet(lookOverride.value?.css ?? th?.css);
	if (customStyle.textContent !== css) customStyle.textContent = css;
});

// Apart from ambient, which the music players own: their tint, when on, wins over this one.
export const autoAccent = signal<string | null>(null);
const picked = new Map<string, string | null>();
const autoSource = computed(() => {
	const th = deck.value?.theme;
	if (editing.value || !th?.auto) return "";
	const media = (state.value as any).media;
	if (th.auto === "music" && media?.has && media.title) return coverUrl(media);
	return photoUrl(th.image) ?? "";
});
effect(() => {
	const url = autoSource.value;
	if (!url || picked.has(url)) return void (autoAccent.value = picked.get(url) ?? null);
	const img = new Image();
	img.src = url;
	img.decode()
		.then(
			() => {
				const pen = Object.assign(document.createElement("canvas"), { width: 32, height: 32 }).getContext("2d", { willReadFrequently: true })!;
				pen.drawImage(img, 0, 0, 32, 32);
				return pickAccent(pen.getImageData(0, 0, 32, 32).data) ?? null;
			},
			() => null
		)
		.then((color) => {
			if (picked.size >= 50) picked.delete(picked.keys().next().value!);
			picked.set(url, color);
			if (autoSource.value === url) autoAccent.value = color;
		});
});

export function useTheme(d: DeckConfig | null, accent?: string, fixed?: string) {
	const tint = editing.value ? null : (ambient.value ?? autoAccent.value);
	const screens = (editing.value ? undefined : lookOverride.value?.accent) ?? accentOf(d?.theme);
	useEffect(() => {
		if (d) applyAccent(fixed || (tint ?? accent ?? screens));
	}, [screens, tint, accent, fixed]);
}
