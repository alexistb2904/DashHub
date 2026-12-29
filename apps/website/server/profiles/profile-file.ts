import type { PackFile } from "../db/schema";

export const SKIP = /(^|\/)(package(-lock)?|tsconfig|composer|renovate|\.?[a-z]*rc)\.json$/i;

const str = (v: unknown, fallback: string) => (typeof v === "string" && v.trim() ? v.trim().slice(0, 80) : fallback);

export function asProfile(path: string, text: string): PackFile | null {
	let data: Record<string, unknown>;
	try {
		data = JSON.parse(text);
	} catch {
		return null;
	}
	if (data?.format !== "dashhub.profile" || !Array.isArray(data.pages) || !data.pages.length) return null;
	const profile = (data.profile ?? {}) as Record<string, unknown>;
	const pages = data.pages as { widgets?: unknown[] }[];
	return {
		path,
		name: str(
			profile.name,
			path
				.split("/")
				.pop()!
				.replace(/\.json$/i, "")
		),
		icon: str(profile.icon, "layers"),
		pages: pages.length,
		widgets: pages.reduce((n, p) => n + (Array.isArray(p?.widgets) ? p.widgets.length : 0), 0),
		requires: Array.isArray(data.requires) ? data.requires.filter((r): r is string => typeof r === "string").slice(0, 40) : [],
		data,
	};
}
