import { useEffect, useRef, useState } from "preact/hooks";
import { t } from "../core/i18n";
import { Icon } from "../core/icons";
import { registerWidget, type WidgetProps } from "../core/registry";
import { editing, guess, send, live as state, type Widget } from "../core/store";
import { Empty } from "./core";

type Channel = { app: string; name: string; volume: number; muted: boolean };

function AppIcon({ app }: { app: string }) {
	const [failed, setFailed] = useState(false);
	if (failed) return <Icon name="volume" size={22} />;
	return <img src={`/p/windows/app_icon?app=${encodeURIComponent(app)}`} width={24} height={24} alt="" loading="lazy" onError={() => setFailed(true)} />;
}

function Row({ w, c }: { w: Widget; c: Channel }) {
	const [local, setLocal] = useState<number | null>(null);
	const flight = useRef<{ busy: boolean; next: number | null }>({ busy: false, next: null });
	const hold = useRef(0);
	const value = local ?? c.volume;

	// One request at a time, the latest value wins, as on the slider.
	const push = (v: number) => {
		const f = flight.current;
		if (f.busy) {
			f.next = v;
			return;
		}
		f.busy = true;
		send(`/api/do/${w.id}`, { do: "windows.app_volume", app: c.app, level: Math.round(v * 100) }).finally(() => {
			f.busy = false;
			const next = f.next;
			f.next = null;
			if (next !== null) push(next);
		});
	};
	useEffect(() => {
		if (local !== null && Math.abs(c.volume - local) < 0.02) setLocal(null);
	}, [c.volume, local]);
	useEffect(() => () => clearTimeout(hold.current), []);

	return (
		<li class={`mixer-row${c.muted ? " muted" : ""}`} style={{ "--v": `${value * 100}%` }}>
			<div class="mixer-fill" />
			<span class="mixer-app" aria-hidden="true">
				<AppIcon app={c.app} />
			</span>
			<span class="mixer-name">{c.name}</span>
			<span class="mixer-pct">{c.muted ? t("hub.muted") : t("hub.n", { n: Math.round(value * 100) })}</span>
			<input
				class="mixer-range"
				type="range"
				min={0}
				max={100}
				value={Math.round(value * 100)}
				aria-label={c.name}
				disabled={editing.value}
				data-noswipe
				onInput={(e) => {
					const v = Number(e.currentTarget.value) / 100;
					setLocal(v);
					push(v);
					clearTimeout(hold.current);
					hold.current = window.setTimeout(() => setLocal(null), 6000);
				}}
			/>
			<button
				class="mixer-mute"
				data-noswipe
				aria-label={t(c.muted ? "hub.unmute_name" : "hub.mute_name", { name: c.name })}
				aria-pressed={c.muted}
				onClick={() => {
					if (editing.value) return;
					guess(["windows", "app_muted", c.app], !c.muted, send(`/api/do/${w.id}`, { do: "windows.app_mute", app: c.app }));
				}}>
				<Icon name={c.muted ? "volume-off" : "volume"} size={22} />
			</button>
		</li>
	);
}

function Mixer({ w, data }: WidgetProps) {
	const s = data ?? state.value;
	const mixer: Channel[] | null | undefined = s.windows?.mixer;
	const muted: Record<string, boolean> = s.windows?.app_muted ?? {};
	if (mixer === null) return <Empty icon="sliders" title={t("hub.app_mixer_unavailable")} hint={t("hub.app_mixer_unavailable_hint")} />;
	if (!mixer?.length) return <Empty icon="volume" title={t("hub.no_app_is_playing")} hint={t("hub.apps_playing_sound_show_here")} />;
	return (
		<ul class="mixer" aria-label={t("hub.app_mixer")}>
			{mixer.map((c) => (
				<Row key={c.app} w={w} c={{ ...c, muted: muted[c.app] ?? c.muted }} />
			))}
		</ul>
	);
}

registerWidget("windows.mixer", Mixer);
