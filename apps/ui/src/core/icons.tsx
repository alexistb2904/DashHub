import { useState } from "preact/hooks";
import { REMIX } from "./remix";

export const ICONS: Record<string, string> = REMIX;

const THEMED = "#theme";

/** An imported image: its file, and whether it takes the colors of the theme. Null for an icon of DashHub. */
export function ownIcon(name?: string) {
	if (!name?.startsWith("img:")) return null;
	const themed = name.endsWith(THEMED),
		file = name.slice(4, themed ? -THEMED.length : undefined);
	return { file, themed, url: `/icons/${encodeURIComponent(file)}` };
}

export const themeIcon = (file: string, themed: boolean) => `img:${file}${themed ? THEMED : ""}`;

let masks = 0;

/** An imported image reduced to its shape, in the color of the text around it. */
export function ThemedImage({ url, size, cover, class: name }: { url: string; size?: number; cover?: boolean; class: string }) {
	const [id] = useState(() => `themed-${++masks}`);
	return (
		<svg class={name} style={{ overflow: "visible" }} width={size} height={size} aria-hidden="true">
			<mask id={id} style={{ maskType: "alpha" }}>
				<image href={url} width="100%" height="100%" preserveAspectRatio={`xMidYMid ${cover ? "slice" : "meet"}`} />
			</mask>
			<rect width="100%" height="100%" fill="currentColor" mask={`url(#${id})`} />
		</svg>
	);
}

export function Icon({ name, size = 24 }: { name?: string; size?: number }) {
	const own = ownIcon(name);
	if (own?.themed) return <ThemedImage url={own.url} size={size} class="icon" />;
	if (own) return <img class="icon-img" src={own.url} width={size} height={size} alt="" />;
	return (
		<svg class="icon" viewBox="0 0 24 24" width={size} height={size} fill="currentColor" aria-hidden="true">
			<path d={ICONS[name ?? ""] ?? ICONS.grid} />
		</svg>
	);
}
