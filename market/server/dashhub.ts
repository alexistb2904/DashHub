import { type Break, VERSION, compare } from "./compat.ts";
import { env } from "./env.ts";

export type Asset = { name: string; url: string; size: number };
type Info = { breaks: Break[]; versions: string[]; assets: Asset[]; downloads: number; at: number };
type Release = { tag_name: string; draft: boolean; prerelease: boolean; assets?: { name: string; browser_download_url: string; size: number; download_count: number }[] };
let cache: Info | null = null;
const HOUR = 60 * 60 * 1000;

async function load(): Promise<Info> {
	const [breaks, releases] = await Promise.all([
		fetch(env.breaksUrl, { signal: AbortSignal.timeout(10_000) })
			.then((r) => (r.ok ? r.json() : { breaks: [] }))
			.then((j: { breaks?: Break[] }) => (j.breaks ?? []).filter((b) => VERSION.test(b.version)))
			.catch(() => cache?.breaks ?? []),
		fetch(`https://api.github.com/repos/${env.dashhubRepo}/releases?per_page=100`, {
			headers: { "user-agent": "dashhub-market", ...(env.githubToken ? { authorization: `Bearer ${env.githubToken}` } : {}) },
			signal: AbortSignal.timeout(10_000),
		})
			.then((r) => (r.ok ? r.json() : null))
			.then((list: Release[] | null) => list?.filter((r) => !r.draft && !r.prerelease && VERSION.test(r.tag_name)) ?? null)
			.catch(() => null),
	]);
	if (!releases) return { breaks, versions: cache?.versions ?? [], assets: cache?.assets ?? [], downloads: cache?.downloads ?? 0, at: Date.now() };
	releases.sort((a, b) => compare(b.tag_name.replace(/^v/, ""), a.tag_name.replace(/^v/, "")));
	const assets = (releases[0]?.assets ?? []).map((a) => ({ name: a.name, url: a.browser_download_url, size: a.size }));
	// Update checks fetch latest.json. Exclude release metadata from the download badge.
	const downloads = releases
		.flatMap((r) => r.assets ?? [])
		.filter((a) => a.name !== "SHA256SUMS.txt" && !/\.(json|sig)$/.test(a.name))
		.reduce((n, a) => n + a.download_count, 0);
	return { breaks: breaks.sort((a, b) => compare(a.version, b.version)), versions: releases.map((r) => r.tag_name.replace(/^v/, "")), assets, downloads, at: Date.now() };
}

/** The plugin API breaks, the published DashHub versions newest first, and the installers of the newest one. Refreshed every hour. */
export async function dashhub() {
	if (!cache || Date.now() - cache.at > HOUR) cache = await load();
	return cache;
}

/** Reloads from GitHub now. If GitHub fails, the previous versions and installers are kept. */
export async function refreshDashhub() {
	cache = await load();
	return cache;
}
