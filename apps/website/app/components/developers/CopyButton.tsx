import { useEffect, useRef, useState } from "react";
import { Icon } from "../ui/Icon";

/** Copies a text, or what an address answers when `from` is given. */
export function CopyButton({ text, from, label, about }: { text?: string; from?: string; label: string; about?: string }) {
	const [status, setStatus] = useState<"idle" | "copied" | "error">("idle");
	const reset = useRef<number | undefined>(undefined);
	useEffect(() => () => window.clearTimeout(reset.current), []);

	async function copy() {
		window.clearTimeout(reset.current);
		const read = async () => {
			if (!from) return new Blob([text!], { type: "text/plain" });
			const res = await fetch(from);
			if (!res.ok) throw new Error(`${from} answered ${res.status}`);
			return new Blob([await res.text()], { type: "text/plain" });
		};
		try {
			// Safari refuses a copy that starts after the download, so the clipboard gets the promise.
			await navigator.clipboard.write([new ClipboardItem({ "text/plain": read() })]);
			setStatus("copied");
		} catch {
			setStatus("error");
		}
		reset.current = window.setTimeout(() => setStatus("idle"), 2200);
	}

	const said = status === "copied" ? "Copied" : status === "error" ? "Could not copy" : "";
	return (
		<>
			<button type="button" className="btn" onClick={copy} aria-label={about && `${label}: ${about}`}>
				<Icon name={status === "copied" ? "check" : status === "error" ? "alert" : "copy"} size={18} />
				<span className="dev-copy">
					<span style={said ? { visibility: "hidden" } : undefined}>{label}</span>
					{said && <span>{said}</span>}
				</span>
			</button>
			<span className="sr" role="status">
				{said}
			</span>
		</>
	);
}
