import { useEffect, useRef, useState } from "react";
import { Icon } from "../ui/Icon";
import { t } from "../../i18n";

type Props = { children: string; language?: string; html?: string };

export function DocCodeBlock({ children, language, html }: Props) {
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
				<button type="button" className="doc-code-copy" aria-label={status === "copied" ? t("common.copied_code") : t("common.copy_code")} onClick={copy}>
					<Icon name={status === "copied" ? "check" : "copy"} size={16} />
					{status === "copied" ? t("common.copied") : t("common.copy")}
				</button>
			</div>
			<pre tabIndex={0} aria-label={language ? t("common.language_example", language) : t("common.code_example")}>
				{html ? <code dangerouslySetInnerHTML={{ __html: html }} /> : <code>{children}</code>}
			</pre>
			<span className={status === "error" ? "doc-code-feedback" : "sr"} role="status">
				{status === "copied" && t("common.code_copied_to_clipboard")}
				{status === "error" && t("common.could_not_copy_select_the_code")}
			</span>
		</div>
	);
}
