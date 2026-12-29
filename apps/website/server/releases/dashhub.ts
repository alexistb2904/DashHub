import { type Break, VERSION, compare } from "../extensions/compat.ts";
import { env } from "../env.ts";

export type Asset = { name: string; url: string; size: number };
type Manifest = { stamp: string; body: string };
type Info = { breaks: Break[]; versions: string[]; assets: Asset[]; downloads: number; manifest: Manifest | null; at: number };
type Release = {
	tag_name: string;
	draft: boolean;
	prerelease: boolean;
	assets?: { name: string; browser_download_url: string; size: number; download_count: number; updated_at: string }[];
};
let cache: Info | null = null;
let loading: Promise<Info> | null = null;
const FRESH = 5 * 60 * 1000;

/** Asks GitHub about the repository of DashHub. */
export const github = (path: string) =>
	fetch(`https://api.github.com/repos/${env.dashhubRepo}/${path}`, {
		headers: { "user-agent": "dashhub-market", ...(env.githubToken ? { authorization: `Bearer ${env.githubToken}` } : {}) },
		signal: AbortSignal.timeout(10_000),
	});

// A Companion release, new notes or a macOS repair replace latest.json under the same tag, so the upload date counts too.
async function loadManifest(releases: Release[]): Promise<Manifest | null> {
	const previous = cache?.manifest ?? null;
	const asset = releases[0]?.assets?.find((a) => a.name === "latest.json");
	if (!asset) return previous;
	const stamp = `${asset.browser_download_url} ${asset.updated_at}`;
	if (previous?.stamp === stamp) return previous;
	try {
		const res = await fetch(asset.browser_download_url, { signal: AbortSignal.timeout(10_000) });
		if (!res.ok) return previous;
		const body = await res.text();
		return JSON.parse(body)?.version ? { stamp, body } : previous;
	} catch {
		return previous;
	}
}

async function load(): Promise<Info> {
	const [breaks, releases] = await Promise.all([
		fetch(env.breaksUrl, { signal: AbortSignal.timeout(10_000) })
			.then((r) => (r.ok ? r.json() : { breaks: [] }))
			.then((j: { breaks?: Break[] }) => (j.breaks ?? []).filter((b) => VERSION.test(b.version)))
			.catch(() => cache?.breaks ?? []),
		github("releases?per_page=100")
			.then((r) => (r.ok ? r.json() : null))
			.then((list: Release[] | null) => list?.filter((r) => !r.draft && !r.prerelease && VERSION.test(r.tag_name)) ?? null)
			.catch(() => null),
	]);
	if (!releases)
		return { breaks, versions: cache?.versions ?? [], assets: cache?.assets ?? [], downloads: cache?.downloads ?? 0, manifest: cache?.manifest ?? null, at: Date.now() };
	releases.sort((a, b) => compare(b.tag_name.replace(/^v/, ""), a.tag_name.replace(/^v/, "")));
	const assets = (releases[0]?.assets ?? []).map((a) => ({ name: a.name, url: a.browser_download_url, size: a.size }));
	// Update checks fetch latest.json. Exclude release metadata from the download badge.
	const downloads = releases
		.flatMap((r) => r.assets ?? [])
		.filter((a) => a.name !== "SHA256SUMS.txt" && !/\.(json|sig)$/.test(a.name))
		.reduce((n, a) => n + a.download_count, 0);
	return {
		breaks: breaks.sort((a, b) => compare(a.version, b.version)),
		versions: releases.map((r) => r.tag_name.replace(/^v/, "")),
		assets,
		downloads,
		manifest: await loadManifest(releases),
		at: Date.now(),
	};
}

export async function dashhub() {
	if (!cache) return refreshDashhub();
	if (Date.now() - cache.at > FRESH) void refreshDashhub();
	return cache;
}

/** Reloads from GitHub now. If GitHub fails, the previous versions and installers are kept. */
export function refreshDashhub() {
	loading ??= load()
		.then((info) => (cache = info))
		.finally(() => (loading = null));
	return loading;
}
