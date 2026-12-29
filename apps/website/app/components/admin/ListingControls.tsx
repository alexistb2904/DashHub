import { useFetcher } from "react-router";
import { t } from "../../i18n";
import { LEVELS, type Level } from "../../status";
import { Icon } from "../ui/Icon";
import { Feedback, type Result } from "./Feedback";

type Listing = { slug: string; blocked: boolean; blockReason: string | null; notice: string | null; noticeLevel: Level };

/** Turns off a profile, a theme or a widget, and puts a notice on its page. The action of the route reads the intents block, unblock, notice and clear-notice. */
export function ListingControls({ listing, reasonLabel, reasonHint, noticeHint }: { listing: Listing; reasonLabel: string; reasonHint: string; noticeHint: string }) {
	const block = useFetcher<Result>();
	const notice = useFetcher<Result>();
	return (
		<>
			<block.Form method="post" className="control">
				<input type="hidden" name="slug" value={listing.slug} />
				<h3>
					<Icon name="forbid" size={16} />
					Turn off
				</h3>
				{listing.blocked ? (
					listing.blockReason && <p className="pre">{listing.blockReason}</p>
				) : (
					<textarea name="reason" maxLength={500} aria-label={reasonLabel} placeholder={reasonHint} />
				)}
				<div className="row">
					<button className={`btn${listing.blocked ? "" : " danger"}`} name="intent" value={listing.blocked ? "unblock" : "block"} disabled={block.state !== "idle"}>
						{listing.blocked ? "Turn back on" : "Turn off"}
					</button>
					<Feedback f={block} />
				</div>
			</block.Form>
			<notice.Form method="post" className="control" key={listing.notice ?? "none"}>
				<input type="hidden" name="slug" value={listing.slug} />
				<h3>
					<Icon name="megaphone" size={16} />
					Notice
				</h3>
				<textarea
					name="notice"
					maxLength={1000}
					defaultValue={listing.notice ?? ""}
					aria-label="Notice text"
					placeholder={noticeHint}
					aria-invalid={notice.data?.field === "notice"}
				/>
				<div className="row">
					<select name="level" defaultValue={listing.noticeLevel} aria-label="Kind of notice" style={{ width: "auto", minHeight: 40 }}>
						{(Object.keys(LEVELS) as Level[]).map((l) => (
							<option key={l} value={l}>
								{t(LEVELS[l])}
							</option>
						))}
					</select>
					<button className="btn primary" name="intent" value="notice" disabled={notice.state !== "idle"}>
						{listing.notice ? "Update" : "Show notice"}
					</button>
					{listing.notice && (
						<button className="btn quiet" name="intent" value="clear-notice" disabled={notice.state !== "idle"}>
							Remove
						</button>
					)}
					<Feedback f={notice} />
				</div>
			</notice.Form>
		</>
	);
}
