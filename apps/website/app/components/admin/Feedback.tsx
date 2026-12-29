import type { useFetcher } from "react-router";

export type Result = { ok?: string; error?: string; field?: string };

/** What the last answer of a form says, once it has come. */
export function Feedback({ f }: { f: ReturnType<typeof useFetcher<Result>> }) {
	if (f.state !== "idle" || !f.data) return null;
	return f.data.error ? (
		<span className="error-text" role="alert">
			{f.data.error}
		</span>
	) : (
		<span className="hint" role="status">
			{f.data.ok}
		</span>
	);
}
