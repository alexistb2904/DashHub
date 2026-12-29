export type Break = { version: string; summary: string };
type Versioned = { dashhub: string; publishedAt: Date };

export const VERSION = /^v?(\d+)\.(\d+)\.(\d+)(?:[-+][0-9A-Za-z.-]+)?$/;

export function compare(a: string, b: string) {
	const pa = a.match(VERSION)?.slice(1, 4).map(Number) ?? [0, 0, 0];
	const pb = b.match(VERSION)?.slice(1, 4).map(Number) ?? [0, 0, 0];
	for (let i = 0; i < 3; i++) if (pa[i] !== pb[i]) return pa[i] - pb[i];
	return 0;
}

export const epoch = (version: string, breaks: Break[]) => breaks.filter((b) => compare(b.version, version) <= 0).length;

export const fits = (release: Versioned, app: string, breaks: Break[]) => compare(release.dashhub, app) <= 0 && epoch(release.dashhub, breaks) === epoch(app, breaks);

export function advise<R extends Versioned>(newestFirst: R[], app: string, breaks: Break[]) {
	const latest = newestFirst[0] ?? null;
	const recommended = newestFirst.find((r) => fits(r, app, breaks)) ?? null;
	const compatible = !!latest && fits(latest, app, breaks);
	const needsUpdate = !!latest && compare(latest.dashhub, app) > 0;
	const between = latest
		? breaks.filter((b) => {
				const [lo, hi] = compare(latest.dashhub, app) < 0 ? [latest.dashhub, app] : [app, latest.dashhub];
				return compare(b.version, lo) > 0 && compare(b.version, hi) <= 0;
			})
		: [];
	return { latest, recommended, compatible, needsUpdate, between };
}
