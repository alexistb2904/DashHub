import { useState } from "react";
import { localPath, t } from "../../i18n";
import { track } from "../../track";
import { Icon } from "../ui/Icon";

type Sent = "share" | "copy" | "failed";
const SAYS: Record<Sent, string> = { share: "common.link_shared", copy: "common.link_copied", failed: "common.open_on_pc" };

async function send(path: string): Promise<Sent | null> {
	const url = `${location.origin + localPath(path)}?utm_source=phone`;
	if (navigator.share)
		try {
			await navigator.share({ title: "DashHub", text: t("common.to_open_on_my_pc"), url });
			return "share";
		} catch (e) {
			// Closed without sharing, or pressed twice while the share sheet opens.
			if (["AbortError", "InvalidStateError"].includes((e as Error).name)) return null;
		}
	// The browser inside an app often has neither sharing nor the clipboard.
	try {
		await navigator.clipboard.writeText(url);
		return "copy";
	} catch {
		return "failed";
	}
}

/* DashHub installs on the PC, and most visitors hold a phone: the link goes there by itself. Hidden on a computer. */
export function SendLink({ path = "/download", primary }: { path?: string; primary?: boolean }) {
	const [sent, setSent] = useState<Sent | null>(null);
	const press = async () => {
		const how = await send(path);
		if (!how) return;
		setSent(how);
		if (how !== "failed") track("send_to_pc", { method: how, page: path });
	};
	return (
		<button type="button" className={`button send-link${primary ? " primary" : ""}`} onClick={press} data-rybbit-event="">
			<Icon name={sent && sent !== "failed" ? "check" : "computer"} size={20} />
			<span role="status">{sent ? t(SAYS[sent], location.host + localPath(path)) : t("common.send_to_my_pc")}</span>
		</button>
	);
}
