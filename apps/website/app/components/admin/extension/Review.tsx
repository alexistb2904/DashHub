import { useEffect, useRef } from "react";
import { useFetcher } from "react-router";
import { Thread } from "../../store/Thread";
import { Icon } from "../../ui/Icon";
import { Feedback } from "./Feedback";
import type { PageData, Result } from "./types";

export function Review({ d }: { d: PageData }) {
	const f = useFetcher<Result>();
	const form = useRef<HTMLFormElement>(null);
	const { ext } = d;
	const open = ext.status === "pending" || ext.status === "changes";
	useEffect(() => {
		if (f.state === "idle" && f.data?.ok) form.current?.reset();
	}, [f.state, f.data]);
	return (
		<section className="box" aria-labelledby="review-title">
			<div className="box-head">
				<h2 id="review-title">Review</h2>
				<span className="hint">The author sees messages and decisions. Internal notes stay with the moderators.</span>
			</div>
			{d.thread.length ? <Thread messages={d.thread} /> : <p className="hint">No messages yet.</p>}
			<f.Form method="post" className="decide" ref={form}>
				<label className="sr" htmlFor="body">
					Message
				</label>
				<textarea
					id="body"
					name="body"
					maxLength={4000}
					placeholder={open ? "What should change, or a word for the author when you publish it." : "A message for the author, or an internal note."}
					aria-invalid={f.data?.field === "body"}
				/>
				<div className="row">
					<label className="check">
						<input type="checkbox" name="internal" />
						Internal note
					</label>
					<button className="btn" name="intent" value="message" disabled={f.state !== "idle"}>
						<Icon name="message" size={16} />
						Send
					</button>
					<span className="spacer" />
					{open && (
						<>
							<button className="btn" name="intent" value="reject" disabled={f.state !== "idle"}>
								Refuse
							</button>
							<button className="btn" name="intent" value="changes" disabled={f.state !== "idle"}>
								<Icon name="edit" size={16} />
								Ask for changes
							</button>
							<button
								className="btn primary"
								name="intent"
								value="approve"
								disabled={f.state !== "idle" || !d.releases.length}
								title={d.releases.length ? undefined : "It has no valid version yet"}>
								<Icon name="check" size={16} />
								Publish
							</button>
						</>
					)}
					{ext.status === "rejected" && (
						<button className="btn primary" name="intent" value="approve" disabled={f.state !== "idle" || !d.releases.length}>
							<Icon name="check" size={16} />
							Publish after all
						</button>
					)}
					{ext.status === "published" && (
						<button className="btn" name="intent" value="hide" disabled={f.state !== "idle"}>
							<Icon name="eyeOff" size={16} />
							Hide from the catalog
						</button>
					)}
					{ext.status === "hidden" && (
						<button className="btn primary" name="intent" value="unhide" disabled={f.state !== "idle"}>
							<Icon name="eye" size={16} />
							Put back in the catalog
						</button>
					)}
				</div>
				<Feedback f={f} />
				{open && !d.releases.length && <p className="hint">It can't be published until the repository has a tag with a valid dashhub.json. See Versions below.</p>}
			</f.Form>
		</section>
	);
}
