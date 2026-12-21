import { useEffect, useRef, useState } from "react";
import { Icon } from "./Icon";

type Props = { children: string; language?: string };

export function DocCodeBlock({ children, language }: Props) {
	const [status, setStatus] = useState<"idle" | "copied" | "error">("idle");
	const reset = useRef<number | undefined>(undefined);

	useEffect(() => () => window.clearTimeout(reset.current), []);

	async function copy() {
		window.clearTimeout(reset.current);
		try {
			await navigator.clipboard.writeText(children);
			setStatus("copied");
			reset.current = window.setTimeout(() => setStatus("idle"), 2200);
		} catch {
			setStatus("error");
		}
	}

	return (
		<div className="doc-code">
			<div className="doc-code-bar">
				{language && <span className="doc-code-language">{language}</span>}
				<button type="button" className="doc-code-copy" aria-label={status === "copied" ? "Copied code" : "Copy code"} onClick={copy}>
					<Icon name={status === "copied" ? "check" : "copy"} size={16} />
					{status === "copied" ? "Copied" : "Copy"}
				</button>
			</div>
			<pre tabIndex={0} aria-label={language ? `${language} example` : "Code example"}>
				<code>{children}</code>
			</pre>
			<span className={status === "error" ? "doc-code-feedback" : "sr"} role="status">
				{status === "copied" && "Code copied to clipboard."}
				{status === "error" && "Could not copy. Select the code to copy it manually."}
			</span>
		</div>
	);
}
