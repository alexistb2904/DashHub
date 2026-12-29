import { appearance } from "../../core/appearance";
import { t } from "../../core/i18n";
import { Icon } from "../../core/icons";

/** No Cast device found, no answer at the address, an answer but no page, a page that can't reach the PC, or a browser nobody saw. */
export type Trouble = "none" | "silent" | "refused" | "blocked" | "browser";

const CHECKS: Record<Trouble, string[]> = {
	none: ["on", "network", "shared", "vpn"],
	silent: ["on", "network", "address", "shared", "vpn"],
	refused: ["busy", "internet", "restart"],
	blocked: ["firewall", "network", "shared", "vpn"],
	browser: ["network", "typed", "shared", "firewall", "vpn"],
};
const TEXTS: Record<string, string> = { typed: "setup.seen_slow_address" };

/** What to check, the likeliest first. `onUsb` is for an Android device, which can do without the network. `onDirect` links the two without it. */
export function NetHelp({ trouble, onUsb, onDirect }: { trouble: Trouble; onUsb?: () => void; onDirect?: () => void }) {
	const text = (check: string) =>
		check === "firewall"
			? t(!appearance.value || appearance.value.os === "Windows" ? "setup.seen_slow_firewall" : "setup.help_firewall")
			: t(TEXTS[check] ?? `setup.help_${check}`);
	return (
		<div class="net-help">
			<strong>{t("setup.help_title")}</strong>
			<ul>
				{CHECKS[trouble].map((check) => (
					<li key={check}>
						{text(check)}
						{check === "shared" && onDirect && (
							<>
								{" "}
								{t("direct.help")}
								<button type="button" class="btn small" onClick={onDirect}>
									<Icon name="wifi" size={14} />
									{t("setup.way_direct")}
								</button>
							</>
						)}
						{check === "shared" && onUsb && (
							<>
								{" "}
								{t("setup.help_usb")}
								<button type="button" class="btn small" onClick={onUsb}>
									<Icon name="plug" size={14} />
									{t("setup.way_usb")}
								</button>
							</>
						)}
					</li>
				))}
			</ul>
		</div>
	);
}
