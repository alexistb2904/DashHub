import { useEffect, useState } from "preact/hooks";
import { t } from "../../core/i18n";
import { api, hosting } from "../../core/store";
import type { ScreensTab } from "../screens/DeviceMap";
import { LinkPanel, type LinkView } from "./LinkPanel";
import { ServerPanel, type ServerView } from "./ServerPanel";
import { reason } from "./shared";

export function Hosting({ onScreens }: { onScreens?: (tab?: ScreensTab) => void }) {
	const [view, setView] = useState<ServerView | { mode: "local"; link: LinkView } | null>(null);
	const [failed, setFailed] = useState<string | null>(null);
	const [tick, setTick] = useState(0);
	const refresh = () => setTick((n) => n + 1);
	useEffect(() => {
		let alive = true;
		const load = () =>
			api("GET", "/api/admin/hosting").then(
				(v) => {
					if (alive) {
						setView(v);
						setFailed(null);
					}
				},
				(e) => alive && setFailed(reason(e))
			);
		void load();
		const id = setInterval(() => document.visibilityState === "visible" && void load(), 4000);
		return () => {
			alive = false;
			clearInterval(id);
		};
	}, [tick]);
	if (failed && !view)
		return (
			<p class="host-error" role="alert">
				{failed}
			</p>
		);
	if (!view)
		return (
			<p class="hint" role="status">
				{t("hosting.loading")}
			</p>
		);
	return view.mode === "server" ? <ServerPanel view={view} refresh={refresh} onScreens={onScreens} /> : <LinkPanel view={view.link} refresh={refresh} onScreens={onScreens} />;
}

export const hostingTab = () => (hosting.value === "server" ? "hosting.tab_server" : "hosting.tab_linked");
