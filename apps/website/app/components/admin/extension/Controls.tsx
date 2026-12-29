import { useFetcher } from "react-router";
import { t } from "../../../i18n";
import { LEVELS, type Level } from "../../../status";
import { Icon } from "../../ui/Icon";
import { Feedback } from "./Feedback";
import type { PageData, Result } from "./types";

export function Controls({ d }: { d: PageData }) {
	const { ext } = d;
	const lock = useFetcher<Result>();
	const block = useFetcher<Result>();
	const notice = useFetcher<Result>();
	return (
		<section className="box" aria-labelledby="controls-title">
			<div className="box-head">
				<h2 id="controls-title">Controls</h2>
			</div>

			<div className="control">
				<h3>
					<Icon name="lock" size={16} />
					Lock the listing
				</h3>
				<p>The author can't edit the text, pictures or repository. New versions keep coming from tags.</p>
				<lock.Form method="post" className="row">
					<button className="btn" name="intent" value={ext.locked ? "unlock" : "lock"} disabled={lock.state !== "idle"}>
						{ext.locked ? "Unlock" : "Lock"}
					</button>
					<Feedback f={lock} />
				</lock.Form>
			</div>

			<div className="control">
				<h3>
					<Icon name="forbid" size={16} />
					Pause downloads
				</h3>
				<p>Install and download stop on the site and in the app, and the page says why. Use it while you look into something odd.</p>
				<block.Form method="post">
					{!ext.blocked && (
						<>
							<label className="sr" htmlFor="reason">
								Reason shown on the page
							</label>
							<textarea
								id="reason"
								name="reason"
								maxLength={500}
								placeholder="Optional. Shown on the extension page, for example: a version sends data the description doesn't mention."
							/>
						</>
					)}
					{ext.blocked && ext.blockReason && <p className="pre">{ext.blockReason}</p>}
					<div className="row">
						<button className={`btn${ext.blocked ? "" : " danger"}`} name="intent" value={ext.blocked ? "unblock" : "block"} disabled={block.state !== "idle"}>
							{ext.blocked ? "Resume downloads" : "Pause downloads"}
						</button>
						<Feedback f={block} />
					</div>
				</block.Form>
			</div>

			<div className="control">
				<h3>
					<Icon name="megaphone" size={16} />
					Notice
				</h3>
				<p>A note on the extension page and in the app, for anything people should know before installing.</p>
				<notice.Form method="post" key={ext.notice ?? "none"}>
					<label className="sr" htmlFor="notice">
						Notice text
					</label>
					<textarea
						id="notice"
						name="notice"
						maxLength={1000}
						defaultValue={ext.notice ?? ""}
						placeholder="For example: version 1.3 needs OBS 31 or later."
						aria-invalid={notice.data?.field === "notice"}
					/>
					<div className="row">
						<label className="sr" htmlFor="level">
							Kind of notice
						</label>
						<select id="level" name="level" defaultValue={ext.noticeLevel} style={{ width: "auto", minHeight: 40 }}>
							{(Object.keys(LEVELS) as Level[]).map((l) => (
								<option key={l} value={l}>
									{t(LEVELS[l])}
								</option>
							))}
						</select>
						<button className="btn primary" name="intent" value="notice" disabled={notice.state !== "idle"}>
							{ext.notice ? "Update" : "Show notice"}
						</button>
						{ext.notice && (
							<button className="btn quiet" name="intent" value="clear-notice" disabled={notice.state !== "idle"}>
								Remove
							</button>
						)}
					</div>
					<Feedback f={notice} />
				</notice.Form>
			</div>
		</section>
	);
}
