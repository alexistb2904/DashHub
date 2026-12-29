import type { useFetcher } from "react-router";
import type { Result } from "./types";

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
