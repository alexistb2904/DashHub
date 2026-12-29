import { BRANDS, MORE, markOf } from "../../content/brands";
import apps from "../../icons/apps.svg?url";
import appsMore from "../../icons/apps-more.svg?url";
import glyphs from "../../icons/glyphs.svg?url";

export function AppIcon({ icon }: { icon: string }) {
	const known = BRANDS.find((b) => b.icon === icon);
	const { color, dark, wide, image } = known ?? MORE.find((b) => b.icon === icon)!;
	return (
		<span className={`home-icon${dark ? " dark" : ""}${wide ? " wide" : ""}`} style={color ? ({ "--brand": color } as React.CSSProperties) : undefined}>
			{image ? (
				<img src={`/home/apps/${icon}.webp`} alt="" width="72" height="72" loading="lazy" decoding="async" />
			) : (
				<svg aria-hidden="true">
					<use href={`${known ? apps : appsMore}#${icon}`} />
				</svg>
			)}
		</span>
	);
}

/** What stands for an extension everywhere in the store: its own logo, else the mark of a bundled one, else its first letter. */
export function ExtensionIcon({
	ext,
	className = "app-icon",
	size,
}: {
	ext: { slug: string; title: string; logo?: string | null; builtin?: boolean };
	className?: string;
	size?: number;
}) {
	const mark = !ext.logo && ext.builtin ? markOf(ext.slug) : undefined;
	return (
		<span
			aria-hidden="true"
			className={`${className}${ext.builtin ? " builtin" : ""}${mark ? " mark" : ""}`}
			style={size ? ({ "--s": `${size}px` } as React.CSSProperties) : undefined}>
			{ext.logo ? (
				<img src={ext.logo} alt="" loading="lazy" referrerPolicy="no-referrer" />
			) : mark?.icon ? (
				<AppIcon icon={mark.icon} />
			) : mark ? (
				<span className="home-icon glyph">
					<svg aria-hidden="true">
						<use href={`${glyphs}#${mark.glyph}`} />
					</svg>
				</span>
			) : (
				ext.title.trim()[0]?.toUpperCase()
			)}
		</span>
	);
}
