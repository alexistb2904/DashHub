import { Link, useFetcher } from "react-router";
import { activity } from "../../../server/admin/audit";
import { requireModerator } from "../../../server/accounts/auth";
import { dashhub, refreshDashhub } from "../../../server/releases/dashhub";
import { traffic } from "../../../server/admin/rybbit";
import { marketStats } from "../../../server/admin/stats";
import { RANGES, pickRange } from "../../range";
import { ActivityLog } from "../../components/admin/Activity";
import { Bars, ExtCell, Figure, Head, Tabs, ago, n, query } from "../../components/admin/ui";
import { Icon } from "../../components/ui/Icon";
import type { Route } from "./+types/dashboard";

export async function loader({ request }: Route.LoaderArgs) {
	await requireModerator(request);
	const range = pickRange(new URL(request.url).searchParams.get("range"));
	const [market, site, recent] = await Promise.all([marketStats(range), traffic(range), activity({ limit: 8 })]);
	const hub = await dashhub();
	return { range, market, site, recent: recent.rows, release: { version: hub.versions[0] ?? null, files: hub.assets.length, at: hub.at } };
}

export async function action({ request }: Route.ActionArgs) {
	await requireModerator(request);
	const hub = await refreshDashhub();
	return { version: hub.versions[0] ?? null, files: hub.assets.length, at: hub.at };
}

function Release({ release }: { release: Route.ComponentProps["loaderData"]["release"] }) {
	const f = useFetcher<typeof action>();
	const r = f.data ?? release;
	return (
		<section className="box" aria-labelledby="rel-title">
			<div className="box-head">
				<h2 id="rel-title">Version and download</h2>
			</div>
			<p>
				{r.version ? (
					<>
						Latest version <strong>{r.version}</strong>, {r.files} files. Checked {ago(new Date(r.at))}.
					</>
				) : (
					"No version found. GitHub may not have answered."
				)}
			</p>
			<f.Form method="post">
				<button type="submit" className="button small" disabled={f.state !== "idle"}>
					{f.state !== "idle" ? "Reloading…" : "Reload from GitHub"}
				</button>
			</f.Form>
		</section>
	);
}

export default function Dashboard({ loaderData: d }: Route.ComponentProps) {
	const m = d.market;
	const a = m.attention;
	const span = RANGES[d.range];
	const todo = [
		{ n: a.waiting, to: "/admin/review", what: "Waiting for review", sub: a.oldest ? `The oldest was sent ${ago(a.oldest)}.` : "New submissions land here." },
		{ n: a.changes, to: "/admin/review?status=changes", what: "Waiting on their author", sub: "Changes were requested. They come back here when the author sends them again." },
		{ n: a.failing, to: "/admin/extensions?flag=errors", what: "Published with tag errors", sub: "Some tags of their repository can't become versions." },
		{ n: a.blocked, to: "/admin/extensions?flag=blocked", what: "Downloads paused", sub: "Lift the pause once the problem is sorted." },
		{ n: a.locked, to: "/admin/extensions?flag=locked", what: "Locked listings", sub: "Their authors can't edit them." },
	];
	return (
		<>
			<Head title="Overview" sub={`The marketplace over the last ${span}, compared with the ${span} before.`}>
				<Tabs
					label="Period"
					items={Object.entries(RANGES).map(([r, label]) => ({ label, to: query("/admin", {}, { range: r === "30" ? undefined : r }), current: String(d.range) === r }))}
				/>
			</Head>

			<div className="a-grid side">
				<div className="a-grid">
					<dl className="figures">
						<Figure label={`Downloads, ${span}`} value={m.downloads.now} before={m.downloads.before} />
						<Figure label={`New accounts, ${span}`} value={m.users.fresh} before={m.users.before} />
						<Figure label={`Likes, ${span}`} value={m.likes.fresh} />
						<Figure label={`Comments, ${span}`} value={m.comments.fresh} />
						<Figure label="Published extensions" value={m.extensions.published ?? 0} />
						<Figure label="Accounts" value={m.users.total} />
					</dl>

					<div className="a-grid two">
						<section className="box" aria-labelledby="dl-title">
							<div className="box-head">
								<h2 id="dl-title">Downloads per day</h2>
								<span className="chart-total">
									<strong>{n(m.downloads.allTime)}</strong> all time
								</span>
							</div>
							<Bars data={m.series.downloads} unit={["download", "downloads"]} label={`Downloads per day, last ${span}`} />
						</section>
						<section className="box" aria-labelledby="su-title">
							<div className="box-head">
								<h2 id="su-title">New accounts per day</h2>
								<span className="chart-total">
									<strong>{n(m.users.total)}</strong> in total
								</span>
							</div>
							<Bars data={m.series.signups} unit={["account", "accounts"]} label={`New accounts per day, last ${span}`} />
						</section>
					</div>

					<SiteTraffic site={d.site} span={span} />

					<section className="box flush" aria-labelledby="top-title">
						<div className="box-head">
							<h2 id="top-title">Most downloaded, {span}</h2>
							<Link to="/admin/extensions?sort=downloads">All extensions</Link>
						</div>
						{m.top.length ? (
							<div className="table-wrap">
								<table className="table">
									<thead>
										<tr>
											<th>Extension</th>
											<th className="num">Downloads</th>
											<th className="num">Share</th>
										</tr>
									</thead>
									<tbody>
										{m.top.map((e) => (
											<tr key={e.slug}>
												<td>
													<ExtCell ext={e} />
												</td>
												<td className="num">{n(e.n)}</td>
												<td className="num muted">{m.downloads.now ? Math.round((e.n / m.downloads.now) * 100) : 0}%</td>
											</tr>
										))}
									</tbody>
								</table>
							</div>
						) : (
							<p className="a-empty">No downloads in this period.</p>
						)}
					</section>
				</div>

				<div className="a-grid">
					<Release release={d.release} />
					<section className="box flush" aria-labelledby="todo-title">
						<div className="box-head">
							<h2 id="todo-title">Needs a look</h2>
						</div>
						<ul className="todo">
							{todo.map((t) => (
								<li key={t.to}>
									<Link to={t.to}>
										<span className={`n${t.n ? "" : " zero"}`}>{n(t.n)}</span>
										<span className="what">
											{t.what}
											<small>{t.sub}</small>
										</span>
										<Icon name="right" size={16} />
									</Link>
								</li>
							))}
						</ul>
					</section>

					<section className="box flush" aria-labelledby="recent-title">
						<div className="box-head">
							<h2 id="recent-title">Recent activity</h2>
							<Link to="/admin/activity">Full log</Link>
						</div>
						<ActivityLog rows={d.recent} empty="Moderation actions show up here." />
					</section>
				</div>
			</div>
		</>
	);
}

function SiteTraffic({ site, span }: { site: Route.ComponentProps["loaderData"]["site"]; span: string }) {
	return (
		<section className="box" aria-labelledby="traffic-title">
			<div className="box-head">
				<h2 id="traffic-title">Site traffic</h2>
				{site.state === "ok" ? (
					<span className="chart-total">
						{site.live !== null && (
							<>
								<strong>{n(site.live)}</strong> on the site now ·{" "}
							</>
						)}
						<Link to="/admin/analytics">Analytics</Link>
					</span>
				) : null}
			</div>
			{site.state === "off" && (
				<p className="callout">
					<Icon name="info" />
					<span>
						Traffic numbers come from Rybbit. Set <code>RYBBIT_HOST</code>, <code>RYBBIT_SITE_ID</code> and <code>RYBBIT_API_KEY</code> (Rybbit, Settings, API keys) on
						the server to see visitors, pages, events, funnels and retention here.
					</span>
				</p>
			)}
			{site.state === "error" && (
				<p className="callout">
					<Icon name="alert" />
					<span>Rybbit didn't answer, so traffic numbers are missing for now. {site.message}</span>
				</p>
			)}
			{site.state === "ok" && (
				<>
					<dl className="figures" style={{ marginBottom: 18 }}>
						<Figure label={`Visitors, ${span}`} value={site.now.users ?? 0} before={site.before.users ?? 0} />
						<Figure label="Page views" value={site.now.pageviews ?? 0} before={site.before.pageviews ?? 0} />
						<Figure label="Bounce rate" value={site.now.bounce_rate == null ? "None" : `${Math.round(site.now.bounce_rate)}%`} />
					</dl>
					<Bars data={site.series.map((p) => ({ day: p.day, value: p.users }))} unit={["visitor", "visitors"]} label={`Visitors per day, last ${span}`} />
				</>
			)}
		</section>
	);
}
