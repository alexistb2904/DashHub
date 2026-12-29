import { useEffect, useState } from "preact/hooks";
import { t } from "../core/i18n";
import { Icon } from "../core/icons";
import { registerWidget, type WidgetProps } from "../core/registry";
import { editing, send, live as state } from "../core/store";
import { Empty } from "./core";
import "../styles/windows.css";

type Win = { id: string; app: string; name: string; title: string; min: boolean; active: boolean };

function AppIcon({ app }: { app: string }) {
	const [failed, setFailed] = useState(false);
	if (failed) return <Icon name="window" size={26} />;
	return <img src={`/p/windows/window_icon?app=${encodeURIComponent(app)}`} width={32} height={32} alt="" loading="lazy" onError={() => setFailed(true)} />;
}

function OpenWindows({ w, data }: WidgetProps) {
	const open: { list: Win[]; note?: string } | undefined = (data ?? state.value).windows_open;
	const [tapped, setTapped] = useState("");
	useEffect(() => setTapped(""), [open]);
	if (open?.note) return <Empty icon="window" title={t("windows.unavailable")} hint={open.note} />;
	if (!open?.list.length) return <Empty icon="window" title={t("windows.none")} hint={t("windows.none_hint")} />;
	return (
		<ul class="wins" aria-label={t("windows.open")}>
			{open.list.map((win) => {
				const active = tapped ? tapped === win.id && !win.active : win.active;
				return (
					<li key={win.id}>
						<button
							class={`win${active ? " active" : ""}${win.min ? " min" : ""}`}
							aria-label={[win.name, win.title, win.min && t("windows.minimized")].filter(Boolean).join(", ")}
							aria-pressed={active}
							onClick={() => {
								if (editing.value) return;
								setTapped(win.id);
								void send(`/api/do/${w.id}`, { do: "windows.window_tap", id: win.id }).then((ok) => ok || setTapped(""));
							}}>
							<span class="win-icon">
								<AppIcon key={win.app} app={win.app} />
							</span>
							<span class="win-text">
								<span class="win-name">{win.name}</span>
								{win.title && win.title !== win.name && <span class="win-title">{win.title}</span>}
							</span>
						</button>
					</li>
				);
			})}
		</ul>
	);
}

registerWidget("windows.open_windows", OpenWindows);
