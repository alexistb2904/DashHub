import { useState } from "react";
import type { Asset } from "../../../server/releases/dashhub";
import { t } from "../../i18n";
import { Icon } from "../ui/Icon";

export const mb = (a: Asset) => `${Math.round(a.size / 1e6)} MB`;

export function Pkg({ title, file, cmd }: { title: string; file: Asset | null; cmd: string | null }) {
	if (!file || !cmd) return null;
	return (
		<div className="pkg">
			<strong>{title}</strong>
			<a className="btn" href={file.url}>
				<Icon name="download" size={18} />.{file.name.split(".").pop()} · {mb(file)}
			</a>
			<Cmd text={cmd} />
		</div>
	);
}

export function Cmd({ text }: { text: string }) {
	const [copied, setCopied] = useState(false);
	return (
		<div className="cmd">
			<pre>
				<code>{text}</code>
			</pre>
			<button
				type="button"
				className="round"
				aria-label={copied ? t("common.copied") : t("download.copy_the_command")}
				onClick={() =>
					navigator.clipboard.writeText(text).then(() => {
						setCopied(true);
						setTimeout(() => setCopied(false), 1600);
					})
				}>
				<Icon name={copied ? "check" : "copy"} size={18} />
			</button>
		</div>
	);
}
