import { useState } from "react";
import { localPath, t } from "../../i18n";
import { Icon } from "../ui/Icon";

/* DashHub installs on the PC, and most visitors hold a phone: the link goes there by itself. Hidden on a computer. */
export function SendLink() {
	const [copied, setCopied] = useState(false);
	const send = async () => {
		const url = location.origin + localPath("/download");
		if (navigator.share) return void navigator.share({ title: "DashHub", url }).catch(() => {});
		await navigator.clipboard.writeText(url);
		setCopied(true);
	};
	return (
		<button type="button" className="button send-link" onClick={send} data-track="send_to_pc">
			<Icon name={copied ? "check" : "computer"} size={20} />
			<span role="status">{t(copied ? "common.link_copied" : "common.send_to_my_pc")}</span>
		</button>
	);
}
