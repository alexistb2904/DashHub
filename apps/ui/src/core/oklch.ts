// Chromium 95, the last WebView on Android 5, has no oklch() and no relative colours. There the accent and the tile inks
// are worked out here and handed to CSS as hex.
export const RELATIVE = typeof CSS === "undefined" || CSS.supports("color", "oklch(from red l c h)");

/** A channel of an sRGB colour, 0 to 255, as linear light. */
export const linear = (v: number) => ((v /= 255) <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4);

let pen: CanvasRenderingContext2D | undefined;

function lch(css: string) {
	pen ??= document.createElement("canvas").getContext("2d", { willReadFrequently: true })!;
	pen.fillStyle = "#000";
	pen.fillStyle = css;
	pen.fillRect(0, 0, 1, 1);
	const [r, g, b] = Array.from(pen.getImageData(0, 0, 1, 1).data.slice(0, 3), linear);
	const l = Math.cbrt(0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b),
		m = Math.cbrt(0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b),
		s = Math.cbrt(0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b);
	const a = 1.9779984951 * l - 2.428592205 * m + 0.4505937099 * s,
		bb = 0.0259040371 * l + 0.7827717662 * m - 0.808675766 * s;
	return [0.2104542553 * l + 0.793617785 * m - 0.0040720468 * s, Math.hypot(a, bb), Math.atan2(bb, a)];
}

export function hex(l: number, c: number, h: number) {
	const a = c * Math.cos(h),
		b = c * Math.sin(h);
	const x = (l + 0.3963377774 * a + 0.2158037573 * b) ** 3,
		y = (l - 0.1055613458 * a - 0.0638541728 * b) ** 3,
		z = (l - 0.0894841775 * a - 1.291485548 * b) ** 3;
	const rgb = [
		4.0767416621 * x - 3.3077115913 * y + 0.2309699292 * z,
		-1.2684380046 * x + 2.6097574011 * y - 0.3413193965 * z,
		-0.0041960863 * x - 0.7034186147 * y + 1.707614701 * z,
	];
	return (
		"#" +
		rgb
			.map((v) =>
				Math.round(255 * Math.min(1, Math.max(0, v <= 0.0031308 ? 12.92 * v : 1.055 * v ** (1 / 2.4) - 0.055)))
					.toString(16)
					.padStart(2, "0")
			)
			.join("")
	);
}

// The same hue with a new lightness and chroma, like oklch(from css l c h). A var() is read off the root first.
export function shift(css: string, to: (l: number, c: number) => [number, number]) {
	const root = getComputedStyle(document.documentElement);
	const [l, c, h] = lch(css.replace(/var\((--[\w-]+)\)/g, (_, name) => root.getPropertyValue(name).trim()));
	return hex(...to(l, c), h);
}

// A literal oklch(l c h) as hex, any other colour as is.
export function flat(css: string) {
	const m = /^oklch\(([\d.]+) ([\d.]+) ([\d.]+)\)$/.exec(css);
	return RELATIVE || !m ? css : hex(Number(m[1]), Number(m[2]), (Number(m[3]) * Math.PI) / 180);
}

// Lightning CSS cannot lower a color-mix() or a relative colour built on a var(). On an engine without them such a value
// falls back to the larger part of the mix, or to the colour it was derived from.
export const DERIVED = /color-mix\(|[a-z]+\(\s*from\s/g;

function split(v: string, by: RegExp) {
	const parts: string[] = [];
	let depth = 0,
		start = 0;
	for (let i = 0; i <= v.length; i++) {
		if (v[i] === "(") depth++;
		else if (v[i] === ")") depth--;
		else if (i === v.length || (!depth && by.test(v[i]))) {
			parts.push(v.slice(start, i).trim());
			start = i + 1;
		}
	}
	return parts.filter(Boolean);
}

export function plain(v: string): string {
	const last = [...v.matchAll(DERIVED)].pop();
	if (last?.index === undefined) return v;
	const open = v.indexOf("(", last.index);
	let end = open;
	for (let depth = 0; end < v.length; end++) if ((depth += v[end] === "(" ? 1 : v[end] === ")" ? -1 : 0) === 0) break;
	const inner = v.slice(open + 1, end);
	let pick: string;
	if (last[0] === "color-mix(") {
		const [a, b] = split(inner, /,/)
			.slice(1)
			.map((part) => {
				const [color, weight] = split(part, /\s/);
				return { color, weight: weight === undefined ? undefined : /^\d+(\.\d+)?%$/.test(weight) ? parseFloat(weight) : NaN };
			});
		const wa = a.weight ?? 100 - (b.weight ?? 50),
			wb = b.weight ?? 100 - wa;
		// A weight worked out at run time is unknown here: the second colour is the base the first is laid over.
		// A colour faded to a quarter or more stays, solid: a word or a fill drawn with it would vanish otherwise.
		if (Number.isNaN(wa + wb)) pick = b.color;
		else if (b.color === "transparent") pick = wa >= 25 ? a.color : b.color;
		else if (a.color === "transparent") pick = wb >= 25 ? b.color : a.color;
		else pick = wb > wa ? b.color : a.color;
	} else pick = split(inner.replace(/^\s*from\s+/, ""), /\s/)[0];
	return plain(v.slice(0, last.index) + pick + v.slice(end + 1));
}

const MIX = typeof CSS === "undefined" || CSS.supports("color", "color-mix(in srgb, red, red)");

// The stylesheets of the extensions are not built here: an old engine gets them through this, read as text, with each such value
// replaced in place. The CSSOM cannot help, it keeps no text for a shorthand built on a var().
export function flatten(css: string, from: string) {
	const base = new URL(from, location.href);
	return css
		.replace(/\/\*[\s\S]*?\*\//g, "")
		.replace(/url\(\s*(['"]?)([^'")]*)\1\s*\)/g, (_, _q, u) => `url("${new URL(u, base)}")`)
		.replace(/([{;]\s*)([-\w]+\s*:)([^;{}]*)/g, (all, lead, prop, value: string) =>
			(!RELATIVE && /[a-z]+\(\s*from\s/.test(value)) || (!MIX && value.includes("color-mix(")) ? lead + prop + plain(value) : all
		);
}
