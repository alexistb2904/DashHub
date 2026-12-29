import { useEffect, useRef, useState, type MouseEvent } from "react";
import { t } from "../../i18n";
import { Icon } from "./Icon";

export function Anchor({ id }: { id: string }) {
	const [copied, setCopied] = useState(false);
	const reset = useRef<number | undefined>(undefined);
	useEffect(() => () => window.clearTimeout(reset.current), []);

	async function copy(e: MouseEvent<HTMLAnchorElement>) {
		if (e.ctrlKey || e.metaKey || e.shiftKey) return;
		window.clearTimeout(reset.current);
		try {
			await navigator.clipboard.writeText(e.currentTarget.href);
			setCopied(true);
			reset.current = window.setTimeout(() => setCopied(false), 2200);
		} catch {
			// The click still puts the link in the address bar.
		}
	}

	return (
		<>
			<a
				className={copied ? "anchor copied" : "anchor"}
				href={`#${id}`}
				title={t("common.copy_the_link_to_this_section")}
				aria-label={t("common.copy_the_link_to_this_section")}
				onClick={copy}>
				{copied ? <Icon name="check" size={16} /> : "#"}
			</a>
			<span className="sr" role="status">
				{copied && t("common.section_link_copied")}
			</span>
		</>
	);
}
