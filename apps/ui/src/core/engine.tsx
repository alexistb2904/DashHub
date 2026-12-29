import { t } from "./i18n";
import { Icon } from "./icons";

// The lists and menus of the editor are popovers tied to their button with CSS anchors. An engine without popovers gets a stand-in from ui.tsx.
// One without anchors opens them, and the editor then places them by hand.
const can = (rule: string) => typeof CSS !== "undefined" && CSS.supports(rule);
export const POPOVERS = typeof HTMLElement !== "undefined" && "popover" in HTMLElement.prototype;
export const ANCHORS = can("position-anchor: --a") && can("top: anchor(bottom)");
// The advice names the Linux app and browsers. An Android WebView gets by on the fallbacks of the editor and cannot follow it.
export const DATED = (!POPOVERS || !ANCHORS) && !(typeof navigator !== "undefined" && /Android/.test(navigator.userAgent));

export function OldEngine() {
	if (!DATED) return null;
	return (
		<p class="hint warn old-engine" role="status">
			<Icon name="alert" size={16} />
			<span>{t("updates.old_engine")}</span>
		</p>
	);
}
