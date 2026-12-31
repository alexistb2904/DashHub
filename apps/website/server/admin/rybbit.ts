import { env } from "../env";

type Overview = { sessions?: number; pageviews?: number; users?: number; bounce_rate?: number | null; session_duration?: number | null; pages_per_session?: number | null };
type Row = { value: string; count: number; percentage?: number };
export type Traffic =
	| { state: "off" }
	| { state: "error"; message: string }
	| {
			state: "ok";
			now: Overview;
			before: Overview;
			series: { day: string; users: number; pageviews: number }[];
			pages: Row[];
			referrers: Row[];
			countries: Row[];
			live: number | null;
	  };

export const rybbitEnabled = () => !!(env.rybbitHost && env.rybbitSiteId && env.rybbitApiKey);

async function call<T>(path: string, query: Record<string, string | number>, body?: unknown) {
	const q = new URLSearchParams(Object.entries(query).map(([k, v]) => [k, String(v)]));
	const res = await fetch(`${env.rybbitHost}/api/sites/${env.rybbitSiteId}${path}?${q}`, {
		method: body ? "POST" : "GET",
		headers: { authorization: `Bearer ${env.rybbitApiKey}`, ...(body ? { "content-type": "application/json" } : {}) },
		body: body ? JSON.stringify(body) : undefined,
		signal: AbortSignal.timeout(10_000),
	});
	if (!res.ok) {
		const body = (await res.json().catch(() => null)) as { error?: string } | null;
		throw new Error(body?.error ? `Rybbit: ${body.error}` : `Rybbit answered ${res.status}.`);
	}
	return res.json() as Promise<T>;
}

const day = (d: Date) => d.toISOString().slice(0, 10);
const cache = new Map<number, { at: number; value: Traffic }>();

export async function traffic(days: number): Promise<Traffic> {
	if (!rybbitEnabled()) return { state: "off" };
	const hit = cache.get(days);
	if (hit && Date.now() - hit.at < 5 * 60_000) return hit.value;
	const end = new Date();
	const start = new Date(end.getTime() - (days - 1) * 86_400_000);
	const prevEnd = new Date(start.getTime() - 86_400_000);
	const prevStart = new Date(prevEnd.getTime() - (days - 1) * 86_400_000);
	const range = { start_date: day(start), end_date: day(end), time_zone: "UTC" };
	const metric = (parameter: string) => call<{ data?: { data?: Row[] } }>("/metric", { parameter, limit: 8, ...range }).then((r) => r.data?.data ?? []);
	let value: Traffic;
	try {
		const [now, before, series, pages, referrers, countries, live] = await Promise.all([
			call<{ data?: Overview }>("/overview", range),
			call<{ data?: Overview }>("/overview", { start_date: day(prevStart), end_date: day(prevEnd), time_zone: "UTC" }),
			call<{ data?: { time: string; users?: number; pageviews?: number }[] }>("/overview/time-series", { bucket: "day", ...range }),
			metric("pathname"),
			metric("referrer"),
			metric("country"),
			call<{ count?: number }>("/live-user-count", { minutes: 5 }).then(
				(r) => r.count ?? null,
				() => null
			),
		]);
		value = {
			state: "ok",
			now: now.data ?? {},
			before: before.data ?? {},
			series: (series.data ?? []).map((p) => ({ day: p.time.slice(0, 10), users: p.users ?? 0, pageviews: p.pageviews ?? 0 })),
			pages,
			referrers,
			countries,
			live,
		};
	} catch (e) {
		value = { state: "error", message: (e as Error).message };
	}
	cache.set(days, { at: Date.now(), value });
	return value;
}

export type FunnelStep = { name: string; type: "page" | "event"; value: string };
type FunnelRow = { step_number: number; step_name: string; sessions: number; conversion_rate: number | null; dropoff_rate: number | null };
export type Insights =
	| { state: "off" }
	| { state: "error"; message: string }
	| {
			state: "ok";
			events: { name: string; count: number }[];
			funnels: { title: string; steps: FunnelRow[] }[];
			retention: { cohort: string; size: number; percentages: (number | null)[] }[];
	  };

/** The custom events the site sends, see app/track.ts. */
export const FUNNELS: { title: string; steps: FunnelStep[] }[] = [
	{
		title: "From the download page to a file",
		steps: [
			{ name: "Opened the download page", type: "page", value: "**/download" },
			{ name: "Downloaded an installer or the Android app", type: "event", value: "download_click" },
		],
	},
	{
		title: "From the download page to the PC",
		steps: [
			{ name: "Opened the download page", type: "page", value: "**/download" },
			{ name: "Sent the link to their PC", type: "event", value: "send_to_pc" },
		],
	},
	{
		title: "From the catalog to an install",
		steps: [
			{ name: "Opened the catalog", type: "page", value: "/extensions" },
			{ name: "Opened an extension", type: "page", value: "/extensions/*" },
			{ name: "Pressed Install", type: "event", value: "install_click" },
		],
	},
	{
		title: "From the guide to a submission",
		steps: [
			{ name: "Read the publishing guide", type: "page", value: "/publishing" },
			{ name: "Opened the form", type: "page", value: "/submit" },
			{ name: "Sent an extension", type: "event", value: "submit_extension" },
		],
	},
];

const insightCache = new Map<number, { at: number; value: Insights }>();

export async function insights(days: number): Promise<Insights> {
	if (!rybbitEnabled()) return { state: "off" };
	const hit = insightCache.get(days);
	if (hit && Date.now() - hit.at < 10 * 60_000) return hit.value;
	const end = new Date();
	const range = { start_date: day(new Date(end.getTime() - (days - 1) * 86_400_000)), end_date: day(end), time_zone: "UTC" };
	let value: Insights;
	try {
		const [events, funnels, retention] = await Promise.all([
			call<{ data?: { eventName: string; count: number }[] }>("/events/names", range),
			Promise.all(FUNNELS.map((f) => call<{ data?: FunnelRow[] }>("/funnels/analyze", range, { steps: f.steps }).then((r) => ({ title: f.title, steps: r.data ?? [] })))),
			call<{ data?: { cohorts?: Record<string, { size: number; percentages: (number | null)[] }> } }>("/retention", { mode: "week", range: 84 }),
		]);
		value = {
			state: "ok",
			events: (events.data ?? []).map((e) => ({ name: e.eventName, count: e.count })).sort((a, b) => b.count - a.count),
			funnels,
			retention: Object.entries(retention.data?.cohorts ?? {})
				.map(([cohort, c]) => ({ cohort, size: c.size, percentages: c.percentages }))
				.sort((a, b) => a.cohort.localeCompare(b.cohort)),
		};
	} catch (e) {
		value = { state: "error", message: (e as Error).message };
	}
	insightCache.set(days, { at: Date.now(), value });
	return value;
}
