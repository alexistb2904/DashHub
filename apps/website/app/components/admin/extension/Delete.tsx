import { useFetcher } from "react-router";
import { Icon } from "../../ui/Icon";
import { Feedback } from "./Feedback";
import type { Result } from "./types";

export function Delete({ slug }: { slug: string }) {
	const f = useFetcher<Result>();
	return (
		<section className="danger-zone" aria-labelledby="delete-title">
			<h2 id="delete-title">Delete for good</h2>
			<p>The listing, versions, likes, comments and uploaded pictures go. The author's repository stays. Hiding it is usually enough.</p>
			<f.Form method="post">
				<label className="sr" htmlFor="confirm">
					Type the extension name to confirm
				</label>
				<input id="confirm" type="text" name="confirm" placeholder={`Type ${slug}`} autoComplete="off" aria-invalid={f.data?.field === "confirm"} />
				<button className="btn danger" name="intent" value="delete" disabled={f.state !== "idle"}>
					<Icon name="trash" size={16} />
					Delete
				</button>
			</f.Form>
			<Feedback f={f} />
		</section>
	);
}
