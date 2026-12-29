import sanitize from "sanitize-html";

export const MAX_SVG = 512 * 1024;

const SHAPES = ["svg", "g", "defs", "symbol", "use", "title", "desc", "path", "rect", "circle", "ellipse", "line", "polyline", "polygon", "text", "tspan", "textPath", "style"];
const PAINT = ["linearGradient", "radialGradient", "stop", "clipPath", "mask", "pattern", "marker"];
const FILTERS = [
	"filter",
	"feBlend",
	"feColorMatrix",
	"feComponentTransfer",
	"feComposite",
	"feDropShadow",
	"feFlood",
	"feFuncA",
	"feFuncB",
	"feFuncG",
	"feFuncR",
	"feGaussianBlur",
	"feMerge",
	"feMergeNode",
	"feMorphology",
	"feOffset",
];

const ATTRS = [
	"id",
	"class",
	"style",
	"xmlns",
	"version",
	"viewBox",
	"preserveAspectRatio",
	"width",
	"height",
	"x",
	"y",
	"x1",
	"y1",
	"x2",
	"y2",
	"cx",
	"cy",
	"r",
	"rx",
	"ry",
	"fx",
	"fy",
	"d",
	"points",
	"pathLength",
	"transform",
	"href",
	"fill",
	"fill-opacity",
	"fill-rule",
	"stroke",
	"stroke-width",
	"stroke-linecap",
	"stroke-linejoin",
	"stroke-miterlimit",
	"stroke-dasharray",
	"stroke-dashoffset",
	"stroke-opacity",
	"opacity",
	"color",
	"display",
	"visibility",
	"overflow",
	"clip-path",
	"clip-rule",
	"clipPathUnits",
	"mask",
	"maskUnits",
	"maskContentUnits",
	"filter",
	"filterUnits",
	"primitiveUnits",
	"offset",
	"stop-color",
	"stop-opacity",
	"gradientUnits",
	"gradientTransform",
	"spreadMethod",
	"patternUnits",
	"patternContentUnits",
	"patternTransform",
	"markerWidth",
	"markerHeight",
	"markerUnits",
	"refX",
	"refY",
	"orient",
	"marker-start",
	"marker-mid",
	"marker-end",
	"font-family",
	"font-size",
	"font-weight",
	"font-style",
	"text-anchor",
	"dominant-baseline",
	"letter-spacing",
	"dx",
	"dy",
	"startOffset",
	"in",
	"in2",
	"result",
	"mode",
	"type",
	"values",
	"stdDeviation",
	"operator",
	"k1",
	"k2",
	"k3",
	"k4",
	"radius",
	"flood-color",
	"flood-opacity",
	"tableValues",
	"slope",
	"intercept",
	"amplitude",
	"exponent",
	"color-interpolation-filters",
	"mix-blend-mode",
	"isolation",
	"shape-rendering",
	"vector-effect",
	"paint-order",
];

// Escapes and entities could spell any of these in disguise, so a value that has one is dropped whole.
const ELSEWHERE = /url\(\s*(?!['"]?#)|@import|image-set\s*\(|expression\s*\(|javascript:|behavior\s*:|\\|&/i;
const local = (value: string) => !ELSEWHERE.test(value);

/** An SVG file reduced to drawing: no scripts, events, links, embedded documents or outside resources. Null if it isn't an SVG. */
export function cleanSvg(source: string): string | null {
	if (source.length > MAX_SVG) return null;
	const out = sanitize(source, {
		parser: { xmlMode: true, decodeEntities: true },
		allowedTags: [...SHAPES, ...PAINT, ...FILTERS],
		allowedAttributes: { "*": ATTRS },
		allowedSchemes: [],
		allowVulnerableTags: true,
		nonTextTags: ["script", "noscript", "textarea", "option", "metadata", "foreignObject", "iframe", "a", "image", "animate", "set"],
		transformTags: {
			"*": (tag, attribs) => {
				if (attribs["xlink:href"] && !attribs.href) attribs.href = attribs["xlink:href"];
				const kept: Record<string, string> = {};
				for (const [name, value] of Object.entries(attribs)) {
					if (name === "href" ? value.trim().startsWith("#") : local(value)) kept[name] = value;
				}
				if (tag === "svg") kept.xmlns = "http://www.w3.org/2000/svg";
				return { tagName: tag, attribs: kept };
			},
		},
	})
		.replace(/<style[^>]*>([\s\S]*?)<\/style>/g, (all, css: string) => (local(css) && !css.includes("<") ? all : ""))
		.trim();
	return /^<svg[\s>]/.test(out) && out.endsWith("</svg>") ? out : null;
}
