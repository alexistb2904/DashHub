import { useFetcher } from "react-router";
import { Icon } from "../../ui/Icon";
import { Ago } from "../ui";
import type { PageData, Result } from "./types";

export function Versions({ d }: { d: PageData }) {
	const f = useFetcher<Result>();
	return (
		<section className="box flush" aria-labelledby="versions-title">
			<div className="box-head">
				<h2 id="versions-title">Versions</h2>
				<f.Form method="post">
					<button className="btn" name="intent" value="sync" disabled={f.state !== "idle"}>
						<Icon name="refresh" size={16} />
						{f.state !== "idle" ? "Reading the tags…" : "Check tags now"}
					</button>
				</f.Form>
			</div>
			{d.ext.syncError && (
				<p className="callout" style={{ padding: "0 20px 14px" }}>
					<Icon name="alert" />
					<span className="pre">Skipped tags: {d.ext.syncError}</span>
				</p>
			)}
			{d.releases.length ? (
				<table className="table">
					<thead>
						<tr>
							<th>Version</th>
							<th>Tag</th>
							<th>Built for</th>
							<th>Released</th>
						</tr>
					</thead>
					<tbody>
						{d.releases.map((r) => (
							<tr key={r.id}>
								<td>{r.version}</td>
								<td className="muted">{r.tag}</td>
								<td>DashHub {r.dashhub}</td>
								<td className="muted">
									<Ago at={r.publishedAt} />
								</td>
							</tr>
						))}
					</tbody>
				</table>
			) : (
				<p className="a-empty">No valid tag yet.</p>
			)}
			<p className="hint" style={{ padding: "10px 20px 16px" }}>
				Last checked <Ago at={d.ext.syncedAt} />.
			</p>
		</section>
	);
}
