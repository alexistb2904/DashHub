import { requireModerator } from "../../../server/auth";
import { env } from "../../../server/env";
import { insights, traffic } from "../../../server/admin/rybbit";
import { RANGES, pickRange } from "../../range";
import { Bars, Figure, Head, Tabs, n, query } from "../../components/admin/ui";
import { Icon } from "../../components/ui/Icon";
import type { Route } from "./+types/analytics";

export async function loader({ request }: Route.LoaderArgs) {
	await requireModerator(request);
	const range = pickRange(new URL(request.url).searchParams.get("range"));
	const [site, more] = await Promise.all([traffic(range), insights(range)]);
	return { range, site, more, dashboard: env.rybbitHost && env.rybbitSiteId ? `${env.rybbitHost}/${env.rybbitSiteId}` : null };
}

const EVENTS: Record<string, string> = {
	download_click: "Downloaded DashHub or the Android app, by os and file",
	install_command: "Copied an install command",
	send_to_pc: "Sent the link to their PC from a phone",
	search_no_results: "Searched and found nothing",
	discord_click: "Opened the Discord invitation",
	install_click: "Pressed Install on an extension page",
	download_zip: "Downloaded a version as a zip",
	like: "Liked an extension",
	comment: "Posted a comment",
	search: "Searched the site or a catalog",
	sign_in_click: "Chose GitHub or Discord to sign in",
	submit_extension: "Sent an extension for review",
	video_play: "Played an extension's video",
};

const duration = (s: number | null | undefined) => {
	if (!s) return "None";
	const m = Math.floor(s / 60);
	return m ? `${m} min ${Math.round(s % 60)} s` : `${Math.round(s)} s`;
};

const region = (() => {
	try {
		return new Intl.DisplayNames(["en"], { type: "region" });
	} catch {
		return null;
	}
})();

export default function Analytics({ loaderData: d }: Route.ComponentProps) {
	const span = RANGES[d.range];
	const { site, more } = d;
	return (
		<>
			<Head title="Analytics" sub={`Visitors and what they do on the site, from Rybbit. Last ${span}.`}>
				<Tabs
					label="Period"
					items={Object.entries(RANGES).map(([r, label]) => ({
						label,
						to: query("/admin/analytics", {}, { range: r === "30" ? undefined : r }),
						current: String(d.range) === r,
					}))}
				/>
				{d.dashboard && (
					<a className="btn" href={d.dashboard} target="_blank" rel="noopener noreferrer">
						<Icon name="external" size={16} />
						Open Rybbit
					</a>
				)}
			</Head>

			{site.state === "off" && (
				<section className="box">
					<p className="callout">
						<Icon name="info" />
						<span>
							Set <code>RYBBIT_HOST</code>, <code>RYBBIT_SITE_ID</code> and <code>RYBBIT_API_KEY</code> on the server. The key comes from Rybbit, Settings, API keys.
							The site already sends the custom events listed below, so the numbers fill in as soon as the key is set.
						</span>
					</p>
				</section>
			)}
			{site.state === "error" && (
				<section className="box">
					<p className="callout">
						<Icon name="alert" />
						<span>Rybbit didn't answer. {site.message}</span>
					</p>
				</section>
			)}

			{site.state === "ok" && (
				<>
					<dl className="figures">
						<Figure label="Visitors" value={site.now.users ?? 0} before={site.before.users ?? 0} />
						<Figure label="Sessions" value={site.now.sessions ?? 0} before={site.before.sessions ?? 0} />
						<Figure label="Page views" value={site.now.pageviews ?? 0} before={site.before.pageviews ?? 0} />
						<Figure label="Pages per session" value={site.now.pages_per_session == null ? "None" : site.now.pages_per_session.toFixed(1)} />
						<Figure label="Bounce rate" value={site.now.bounce_rate == null ? "None" : `${Math.round(site.now.bounce_rate)}%`} />
						<Figure label="Time on site" value={duration(site.now.session_duration)} />
					</dl>

					<div className="a-grid two" style={{ marginTop: 16 }}>
						<section className="box" aria-labelledby="v-title">
							<div className="box-head">
								<h2 id="v-title">Visitors per day</h2>
								{site.live !== null && (
									<span className="chart-total">
										<strong>{n(site.live)}</strong> on the site now
									</span>
								)}
							</div>
							<Bars data={site.series.map((p) => ({ day: p.day, value: p.users }))} unit={["visitor", "visitors"]} label={`Visitors per day, last ${span}`} />
						</section>
						<section className="box" aria-labelledby="pv-title">
							<div className="box-head">
								<h2 id="pv-title">Page views per day</h2>
							</div>
							<Bars
								data={site.series.map((p) => ({ day: p.day, value: p.pageviews }))}
								unit={["page view", "page views"]}
								label={`Page views per day, last ${span}`}
							/>
						</section>
					</div>

					<div className="a-grid two" style={{ marginTop: 16 }}>
						<Top title="Top pages" rows={site.pages} label={(v) => v} />
						<Top title="Where visitors come from" rows={site.referrers} label={(v) => v || "Direct or unknown"} />
					</div>
					<div className="a-grid two" style={{ marginTop: 16 }}>
						<Top title="Countries" rows={site.countries} label={(v) => (v && region?.of(v)) || v || "Unknown"} />
						<Events more={more} />
					</div>
				</>
			)}

			{more.state === "ok" && (
				<>
					<div className="a-grid two" style={{ marginTop: 16 }}>
						{more.funnels.map((f) => (
							<section key={f.title} className="box" aria-label={f.title}>
								<div className="box-head">
									<h2>{f.title}</h2>
									{f.steps.length > 0 && (
										<span className="chart-total">
											<strong>{f.steps.at(-1)?.conversion_rate == null ? "0" : Math.round(f.steps.at(-1)!.conversion_rate!)}%</strong> make it to the end
										</span>
									)}
								</div>
								{f.steps.length && f.steps[0].sessions ? (
									<ol className="funnel">
										{f.steps.map((s) => (
											<li key={s.step_number}>
												<span>{s.step_name}</span>
												<span className="rate">
													{n(s.sessions)} sessions{s.step_number > 1 && s.dropoff_rate != null ? `, ${Math.round(s.dropoff_rate)}% dropped` : ""}
												</span>
												<span className="track" aria-hidden="true">
													<span className="fill" style={{ display: "block", width: `${(s.sessions / f.steps[0].sessions) * 100}%` }} />
												</span>
											</li>
										))}
									</ol>
								) : (
									<p className="a-empty">No sessions reached the first step in this period.</p>
								)}
							</section>
						))}
					</div>
					<Retention rows={more.retention} />
				</>
			)}
			{more.state === "error" && site.state === "ok" && (
				<section className="box" style={{ marginTop: 16 }}>
					<p className="callout">
						<Icon name="alert" />
						<span>Events, funnels and retention didn't load. {more.message}</span>
					</p>
				</section>
			)}
		</>
	);
}

function Top({ title, rows, label }: { title: string; rows: { value: string; count: number; percentage?: number }[]; label: (v: string) => string }) {
	const max = Math.max(1, ...rows.map((r) => r.count));
	return (
		<section className="box flush" aria-label={title}>
			<div className="box-head">
				<h2>{title}</h2>
			</div>
			{rows.length ? (
				<table className="table">
					<thead>
						<tr>
							<th>{title === "Top pages" ? "Page" : title === "Countries" ? "Country" : "Source"}</th>
							<th className="num">Sessions</th>
						</tr>
					</thead>
					<tbody>
						{rows.map((r) => (
							<tr key={r.value}>
								<td className="share" style={{ "--w": `${(r.count / max) * 100}%` } as React.CSSProperties}>
									<span>{label(r.value)}</span>
								</td>
								<td className="num">
									{n(r.count)}
									{r.percentage != null && <span className="muted"> · {Math.round(r.percentage)}%</span>}
								</td>
							</tr>
						))}
					</tbody>
				</table>
			) : (
				<p className="a-empty">Nothing in this period.</p>
			)}
		</section>
	);
}

function Events({ more }: { more: Route.ComponentProps["loaderData"]["more"] }) {
	const rows = more.state === "ok" ? more.events : [];
	const counts = new Map(rows.map((e) => [e.name, e.count]));
	const names = [...new Set([...Object.keys(EVENTS), ...rows.map((e) => e.name)])].sort((a, b) => (counts.get(b) ?? 0) - (counts.get(a) ?? 0));
	return (
		<section className="box flush" aria-labelledby="ev-title">
			<div className="box-head">
				<h2 id="ev-title">Custom events</h2>
			</div>
			<table className="table">
				<thead>
					<tr>
						<th>Event</th>
						<th className="num">Times</th>
					</tr>
				</thead>
				<tbody>
					{names.map((name) => (
						<tr key={name}>
							<td>
								<code>{name}</code>
								{EVENTS[name] && <span className="muted"> · {EVENTS[name]}</span>}
							</td>
							<td className="num">{n(counts.get(name) ?? 0)}</td>
						</tr>
					))}
				</tbody>
			</table>
		</section>
	);
}

function Retention({ rows }: { rows: { cohort: string; size: number; percentages: (number | null)[] }[] }) {
	const weeks = Math.max(0, ...rows.map((r) => r.percentages.length));
	const fmt = new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "short", timeZone: "UTC" });
	return (
		<section className="box flush" style={{ marginTop: 16 }} aria-labelledby="ret-title">
			<div className="box-head">
				<h2 id="ret-title">Returning visitors by week</h2>
				<span className="hint">Of the people who first came in a given week, the share that came back each week after.</span>
			</div>
			{rows.length ? (
				<div className="table-wrap">
					<table className="table cohorts">
						<thead>
							<tr>
								<th>First visit</th>
								<th className="num">People</th>
								{Array.from({ length: weeks }, (_, i) => (
									<th key={i} className="num">
										{i === 0 ? "Week 0" : `+${i}`}
									</th>
								))}
							</tr>
						</thead>
						<tbody>
							{rows.map((r) => (
								<tr key={r.cohort}>
									<td className="muted">Week of {fmt.format(new Date(`${r.cohort.slice(0, 10)}T00:00:00Z`))}</td>
									<td className="num">{n(r.size)}</td>
									{Array.from({ length: weeks }, (_, i) => {
										const p = r.percentages[i];
										return (
											<td
												key={i}
												className="cell"
												style={
													p == null
														? undefined
														: {
																background: `color-mix(in oklab, #c8565c ${Math.round(12 + (p / 100) * 88)}%, var(--tile))`,
																color: p > 45 ? "var(--on-accent)" : "var(--text)",
															}
												}>
												{p == null ? "" : `${Math.round(p)}%`}
											</td>
										);
									})}
								</tr>
							))}
						</tbody>
					</table>
				</div>
			) : (
				<p className="a-empty">Not enough visits yet to show who comes back.</p>
			)}
		</section>
	);
}
