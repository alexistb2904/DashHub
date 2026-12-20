import { useEffect, useMemo, useRef, useState } from "preact/hooks";
import { t } from "../core/i18n";
import { Icon } from "../core/icons";
import { registerWidget, type WidgetProps } from "../core/registry";
import { api, editing, editingServer } from "../core/store";
import { Empty } from "./core";

export const FFMPEG_URL = "https://ffmpeg.org/download.html";

export const videoUrl = (name: unknown) => (typeof name === "string" && /^([0-9a-f]{24}|[0-9a-f]{32})\.(mp4|m4v|mov|webm|mkv|avi)$/.test(name) ? `/videos/${name}` : undefined);

// Plays only while the tile is on screen: another page, a hidden tab or a screen gone to sleep costs nothing.
function useShown(el: { current: HTMLElement | null }) {
	const [shown, setShown] = useState(true);
	useEffect(() => {
		const node = el.current;
		if (!node) return;
		let seen = true;
		const sync = () => setShown(seen && !document.hidden);
		const io = new IntersectionObserver(([e]) => {
			seen = e.isIntersecting;
			sync();
		});
		io.observe(node);
		document.addEventListener("visibilitychange", sync);
		return () => {
			io.disconnect();
			document.removeEventListener("visibilitychange", sync);
		};
	}, []);
	return shown;
}

type Info = { ffmpeg: boolean; remote: boolean; videos: string[] };
const REFRESH = 10 * 60 * 1000;

// Whether this screen can play videos, and a folder's videos, listed again every few minutes while the tile shows.
function useInfo(w: WidgetProps["w"], shown: boolean) {
	const folder = w.source === "folder" ? w.folder : "";
	const [info, setInfo] = useState<Info | null>(null);
	const [tick, setTick] = useState(0);
	useEffect(() => {
		const stop = new AbortController();
		api<Partial<Info>>("GET", `/api/video/${encodeURIComponent(w.id)}${editingServer ? "?deck=server" : ""}`, undefined, stop.signal)
			.then((r) => setInfo({ ffmpeg: r.ffmpeg !== false, remote: Boolean(r.remote), videos: Array.isArray(r.videos) ? r.videos : [] }))
			.catch(() => !stop.signal.aborted && setInfo((i) => i ?? { ffmpeg: true, remote: false, videos: [] }));
		return () => stop.abort();
	}, [w.id, folder, tick]);
	useEffect(() => {
		if (!folder || !shown) return;
		const id = window.setInterval(() => setTick((n) => n + 1), editing.value ? 3000 : REFRESH);
		return () => clearInterval(id);
	}, [folder, shown]);
	return info;
}

export function NoFfmpeg({ hint }: { hint: string }) {
	return (
		<div class="empty-state">
			<span class="es-icon">
				<Icon name="alert" size={26} />
			</span>
			<span class="es-title">{t("hub.video_no_ffmpeg")}</span>
			<span class="es-hint">
				{hint}{" "}
				<a href={FFMPEG_URL} target="_blank" rel="noopener noreferrer">
					{t("hub.video_get_ffmpeg")}
				</a>
			</span>
		</div>
	);
}

// The first video that can play from `at` on. A video still being converted is asked again a little later.
const LOOK_AHEAD = 5;

function Video({ w }: WidgetProps) {
	const root = useRef<HTMLDivElement>(null);
	const player = useRef<HTMLVideoElement>(null);
	const shown = useShown(root);
	const info = useInfo(w, shown);
	const fromFolder = w.source === "folder";
	const names: string[] = (fromFolder ? (info?.videos ?? []) : Array.isArray(w.videos) ? w.videos : []).filter((v: unknown) => videoUrl(v));
	const key = names.join("|");
	const list = useMemo(() => {
		const out = [...names];
		if (w.shuffle)
			for (let i = out.length - 1; i > 0; i--) {
				const j = Math.floor(Math.random() * (i + 1));
				[out[i], out[j]] = [out[j], out[i]];
			}
		return out;
	}, [key, w.shuffle]);
	const playlist = w.design === "playlist";
	const [at, setAt] = useState(0);
	const [pick, setPick] = useState<{ at: number; url: string } | null>(null);
	const [wait, setWait] = useState<"preparing" | "broken" | null>(null);
	const usable = Boolean(info?.ffmpeg && !info.remote && list.length);
	useEffect(() => {
		setAt(0);
		setPick(null);
	}, [key, w.shuffle]);
	useEffect(() => {
		if (!usable) return;
		let alive = true;
		let timer = 0;
		const look = async () => {
			let preparing = false;
			for (let k = 0; k < Math.min(list.length, LOOK_AHEAD); k++) {
				const i = (at + k) % list.length;
				const url = videoUrl(list[i])!;
				const res = await fetch(url, { method: "HEAD" }).catch(() => null);
				if (!alive) return;
				if (res?.status === 200) {
					setPick({ at: i, url });
					setWait(null);
					return;
				}
				preparing ||= res?.status === 202 || !res;
			}
			setWait(preparing ? "preparing" : "broken");
			timer = window.setTimeout(look, preparing ? 5000 : 60000);
		};
		void look();
		return () => {
			alive = false;
			clearTimeout(timer);
		};
	}, [usable, key, at]);
	const quiet = !w.sound || editing.value;
	useEffect(() => {
		const v = player.current;
		if (!v) return;
		if (!shown) return v.pause();
		// A browser may refuse to start a video with sound before a touch: it then plays muted rather than not at all.
		v.play().catch(() => {
			if (v.muted) return;
			v.muted = true;
			void v.play().catch(() => {});
		});
	}, [shown, pick?.url, quiet]);
	const fails = useRef(0);
	const next = () => (list.length > 1 && pick ? setAt((pick.at + 1) % list.length) : setWait("broken"));
	const failed = () => (++fails.current >= list.length ? setWait("broken") : next());
	let body;
	if (!info) body = null;
	else if (info.remote) body = <Empty icon="video" title={t("hub.video_remote")} hint={t("hub.video_remote_hint")} />;
	else if (!info.ffmpeg) body = <NoFfmpeg hint={t("hub.video_no_ffmpeg_hint")} />;
	else if (!list.length)
		body =
			fromFolder && w.folder ? (
				<Empty icon="folder" title={t("hub.video_folder_empty")} hint={t("hub.video_folder_empty_hint")} />
			) : (
				<Empty icon="video" title={t("hub.video_empty")} hint={t(editing.value ? "hub.video_empty_hint_editor" : "hub.video_empty_hint")} />
			);
	else if (pick && !wait)
		body = (
			<video
				ref={player}
				key={pick.url}
				class="gl-img"
				src={pick.url}
				muted={quiet}
				loop={!playlist || list.length === 1}
				playsInline
				preload="auto"
				onPlaying={() => (fails.current = 0)}
				onEnded={next}
				onError={failed}
			/>
		);
	else if (wait === "preparing") body = <Empty icon="timer" title={t("hub.video_preparing")} hint={t("hub.video_preparing_hint")} />;
	else if (wait === "broken") body = <Empty icon="alert" title={t("hub.video_broken")} hint={t("hub.video_broken_hint")} />;
	return (
		<div ref={root} class={`gallery fit-${w.fit === "contain" ? "contain" : "cover"}`}>
			{body}
		</div>
	);
}

registerWidget("video", Video);
