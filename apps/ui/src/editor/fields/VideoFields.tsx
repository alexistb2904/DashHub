import { signal } from "@preact/signals";
import { useEffect, useRef, useState } from "preact/hooks";
import { t } from "../../core/i18n";
import { Icon } from "../../core/icons";
import { api, editingServer, say } from "../../core/store";
import { FFMPEG_URL, videoUrl } from "../../widgets/Video";

const VIDEO_MAX = 2 * 1024 ** 3;
const ffmpeg = signal<boolean | null>(null);

function useFfmpeg() {
	useEffect(() => {
		if (ffmpeg.value === null)
			api<{ ffmpeg?: boolean }>("GET", "/api/video/status")
				.then((r) => (ffmpeg.value = r.ffmpeg !== false))
				.catch(() => {});
	}, []);
	return ffmpeg.value;
}

// The editor of the server's pages runs on a linked PC: its ffmpeg says nothing about the server's, so it is not asked.
export function VideoStatus() {
	const found = useFfmpeg();
	if (editingServer)
		return (
			<p class="hint" role="note">
				{t("editor.video_server_pages")}
			</p>
		);
	if (found !== false) return null;
	return (
		<p class="hint warn" role="alert">
			<Icon name="alert" size={14} /> {t("editor.video_no_ffmpeg")}{" "}
			<a href={FFMPEG_URL} target="_blank" rel="noopener noreferrer">
				{FFMPEG_URL}
			</a>
		</p>
	);
}

function upload(file: File, progress: (part: number) => void) {
	return new Promise<string>((done, fail) => {
		if (file.size > VIDEO_MAX) return fail(new Error(t("editor.video_too_big")));
		const x = new XMLHttpRequest();
		x.open("POST", `/api/admin/video?${new URLSearchParams({ name: file.name })}`);
		x.upload.onprogress = (e) => e.lengthComputable && progress(e.loaded / e.total);
		x.onload = () => {
			let name: unknown;
			try {
				name = JSON.parse(x.responseText).name;
			} catch {
				name = undefined;
			}
			if (x.status === 200 && videoUrl(name)) done(name as string);
			else fail(new Error((x.status !== 200 && x.responseText) || t("hub.error_status", { status: x.status })));
		};
		x.onerror = () => fail(new Error(t("hub.the_pc_didnt_answer")));
		x.send(file);
	});
}

export function VideosField({ id, value, set }: { id: string; value: string[]; set: (v: string[]) => void }) {
	const found = useFfmpeg();
	const latest = useRef(value);
	latest.current = value;
	const input = useRef<HTMLInputElement>(null);
	const [busy, setBusy] = useState<{ n: number; total: number; part: number } | null>(null);
	const add = async (files: File[]) => {
		if (busy || !files.length) return;
		const done: string[] = [];
		for (const [i, file] of files.entries()) {
			setBusy({ n: i + 1, total: files.length, part: 0 });
			try {
				done.push(await upload(file, (part) => setBusy({ n: i + 1, total: files.length, part })));
			} catch (e) {
				say(files.length > 1 ? `${file.name}: ${(e as Error).message}` : (e as Error).message);
			}
		}
		setBusy(null);
		if (done.length) set([...new Set([...latest.current, ...done])]);
	};
	const move = (from: number, to: number) => {
		if (to < 0 || to >= value.length || from === to) return;
		const next = [...value];
		next.splice(to, 0, ...next.splice(from, 1));
		set(next);
	};
	const off = editingServer || found === false;
	return (
		<>
			<div
				class="photo-list"
				onDragOver={(e) => e.preventDefault()}
				onDrop={(e) => {
					e.preventDefault();
					if (!off) void add([...(e.dataTransfer?.files ?? [])].filter((f) => f.type.startsWith("video/") || /\.(mkv|avi|mov|m4v)$/i.test(f.name)));
				}}>
				{value.map((name, i) => (
					<figure key={name} class="photo-cell">
						{videoUrl(name) && (
							<video
								src={`${videoUrl(name)}#t=0.5`}
								muted
								preload="metadata"
								aria-label={t("editor.video_n", { n: i + 1, total: value.length })}
								style={{ display: "block", width: "100%", height: "100%", objectFit: "cover" }}
							/>
						)}
						<span class="photo-tools">
							<button type="button" class="mini" aria-label={t("editor.photo_move_earlier")} title={t("editor.photo_move_earlier")} disabled={i === 0} onClick={() => move(i, i - 1)}>
								<Icon name="chevron-left" size={16} />
							</button>
							<button
								type="button"
								class="mini"
								aria-label={t("editor.photo_move_later")}
								title={t("editor.photo_move_later")}
								disabled={i === value.length - 1}
								onClick={() => move(i, i + 1)}>
								<Icon name="chevron-right" size={16} />
							</button>
							<button type="button" class="mini danger" aria-label={t("editor.video_remove")} title={t("editor.video_remove")} onClick={() => set(value.filter((x) => x !== name))}>
								<Icon name="x" size={16} />
							</button>
						</span>
					</figure>
				))}
				<button type="button" id={id} class="photo-add" disabled={!!busy || off} aria-busy={!!busy} onClick={() => input.current?.click()}>
					<Icon name={busy ? "upload" : "plus"} size={20} />
					<span aria-live="polite">
						{busy
							? t(busy.total > 1 ? "editor.video_adding_n" : "editor.video_adding", { n: busy.n, total: busy.total, percent: Math.round(busy.part * 100) })
							: t("editor.videos_add")}
					</span>
				</button>
			</div>
			<span class="hint">{t("editor.videos_hint")}</span>
			<input
				ref={input}
				type="file"
				accept="video/*,.mkv,.avi,.mov,.m4v"
				multiple
				hidden
				onChange={(e) => {
					void add([...(e.currentTarget.files ?? [])]);
					e.currentTarget.value = "";
				}}
			/>
		</>
	);
}
