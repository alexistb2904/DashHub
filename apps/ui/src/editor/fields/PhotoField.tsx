import { useRef, useState } from "preact/hooks";
import { photoUrl } from "../../core/appearance";
import { t } from "../../core/i18n";
import { Icon } from "../../core/icons";
import { editingServer, say } from "../../core/store";

const PHOTO_MAX = 5_000_000;
const PHOTO_TYPES = "image/png,image/jpeg,image/webp,image/gif";
const PHOTO_SIDES = [4096, 3072, 2560, 1920, 1440, 1080];

const encode = (canvas: HTMLCanvasElement, type: string, quality: number) => new Promise<Blob | null>((done) => canvas.toBlob(done, type, quality));

// A photo that fits is sent as it is. Past the limit it loses as little as it can: quality first, then size, step by step.
async function shrink(file: File): Promise<Blob> {
	if (file.size <= PHOTO_MAX && PHOTO_TYPES.split(",").includes(file.type)) return file;
	const bitmap = await createImageBitmap(file).catch(() => {
		throw new Error(t("editor.photo_unreadable"));
	});
	const long = Math.max(bitmap.width, bitmap.height);
	const sides = [Math.min(long, PHOTO_SIDES[0]), ...PHOTO_SIDES.filter((s) => s < Math.min(long, PHOTO_SIDES[0]))];
	const canvas = document.createElement("canvas");
	try {
		for (const side of sides) {
			const k = side / long;
			canvas.width = Math.max(1, Math.round(bitmap.width * k));
			canvas.height = Math.max(1, Math.round(bitmap.height * k));
			canvas.getContext("2d")!.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
			for (const quality of side === sides[sides.length - 1] ? [0.92, 0.85, 0.78, 0.65, 0.5] : [0.92, 0.85, 0.78]) {
				let blob = await encode(canvas, "image/webp", quality);
				if (blob?.type !== "image/webp") blob = await encode(canvas, "image/jpeg", quality);
				if (blob && blob.size <= PHOTO_MAX) return blob;
			}
		}
	} finally {
		bitmap.close();
	}
	throw new Error(t("editor.photo_too_big"));
}

export async function uploadPhoto(file: File): Promise<string> {
	const body = await shrink(file);
	const res = await fetch(`/api/admin/photo${editingServer ? "?deck=server" : ""}`, { method: "POST", body }).catch(() => {
		throw new Error(t("hub.the_pc_didnt_answer"));
	});
	if (!res.ok) throw new Error((await res.text()) || t("hub.error_status", { status: res.status }));
	const { name } = await res.json();
	if (!photoUrl(name)) throw new Error(t("hub.error_status", { status: res.status }));
	return name;
}

export function usePhotoUpload(multiple: boolean, onAdd: (names: string[]) => void) {
	const [busy, setBusy] = useState<[number, number] | null>(null);
	const input = useRef<HTMLInputElement>(null);
	const add = async (files: File[]) => {
		if (busy || !files.length) return;
		const done: string[] = [];
		for (const [i, file] of files.entries()) {
			setBusy([i + 1, files.length]);
			try {
				done.push(await uploadPhoto(file));
			} catch (e) {
				say(files.length > 1 ? `${file.name}: ${(e as Error).message}` : (e as Error).message);
			}
		}
		setBusy(null);
		if (done.length) onAdd(done);
	};
	const picker = (
		<input
			ref={input}
			type="file"
			accept="image/*"
			multiple={multiple}
			hidden
			onChange={(e) => {
				void add([...(e.currentTarget.files ?? [])]);
				e.currentTarget.value = "";
			}}
		/>
	);
	const dropped = (e: DragEvent) => [...(e.dataTransfer?.files ?? [])].filter((f) => f.type.startsWith("image/"));
	return { busy, add, picker, pick: () => input.current?.click(), dropped };
}

const busyText = (busy: [number, number]) => (busy[1] > 1 ? t("editor.photo_adding_n", { n: busy[0], total: busy[1] }) : t("editor.photo_adding"));

export function PhotoField({ id, value, set }: { id: string; value: string; set: (v: string | undefined) => void }) {
	const { busy, add, picker, pick, dropped } = usePhotoUpload(false, ([name]) => set(name));
	return (
		<div
			class="photo-one"
			onDragOver={(e) => e.preventDefault()}
			onDrop={(e) => {
				e.preventDefault();
				void add(dropped(e).slice(0, 1));
			}}>
			{photoUrl(value) && <img class="photo-thumb" src={photoUrl(value)} alt="" decoding="async" />}
			<div class="row wrap">
				<button type="button" id={id} class={`btn${value ? "" : " dashed"}`} disabled={!!busy} aria-busy={!!busy} onClick={pick}>
					<Icon name={busy ? "upload" : "image"} size={16} />
					{busy ? busyText(busy) : t(value ? "editor.photo_replace" : "editor.photo_choose")}
				</button>
				{value && !busy && (
					<button type="button" class="btn ghost" onClick={() => set(undefined)}>
						<Icon name="trash" size={16} />
						{t("editor.photo_remove")}
					</button>
				)}
			</div>
			{picker}
		</div>
	);
}

/** The buttons over one item of a list of photos or videos. */
export function MediaTools({
	index,
	count,
	removeLabel,
	onMove,
	onRemove,
}: {
	index: number;
	count: number;
	removeLabel: string;
	onMove: (to: number) => void;
	onRemove: () => void;
}) {
	return (
		<span class="photo-tools">
			<button
				type="button"
				class="mini"
				aria-label={t("editor.photo_move_earlier")}
				title={t("editor.photo_move_earlier")}
				disabled={index === 0}
				onClick={() => onMove(index - 1)}>
				<Icon name="chevron-left" size={16} />
			</button>
			<button
				type="button"
				class="mini"
				aria-label={t("editor.photo_move_later")}
				title={t("editor.photo_move_later")}
				disabled={index === count - 1}
				onClick={() => onMove(index + 1)}>
				<Icon name="chevron-right" size={16} />
			</button>
			<button type="button" class="mini danger" aria-label={removeLabel} title={removeLabel} onClick={onRemove}>
				<Icon name="x" size={16} />
			</button>
		</span>
	);
}

export function PhotosField({ id, value, set }: { id: string; value: string[]; set: (v: string[]) => void }) {
	const latest = useRef(value);
	latest.current = value;
	const { busy, add, picker, pick, dropped } = usePhotoUpload(true, (names) => set([...new Set([...latest.current, ...names])]));
	const dragged = useRef<number | null>(null);
	const move = (from: number, to: number) => {
		if (to < 0 || to >= value.length || from === to) return;
		const next = [...value];
		next.splice(to, 0, ...next.splice(from, 1));
		set(next);
	};
	return (
		<>
			<div
				class="photo-list"
				onDragOver={(e) => e.preventDefault()}
				onDrop={(e) => {
					e.preventDefault();
					if (dragged.current === null) void add(dropped(e));
				}}>
				{value.map((name, i) => (
					<figure
						key={name}
						class="photo-cell"
						draggable
						onDragStart={() => (dragged.current = i)}
						onDragEnd={() => (dragged.current = null)}
						onDrop={(e) => {
							if (dragged.current === null) return;
							e.preventDefault();
							e.stopPropagation();
							move(dragged.current, i);
							dragged.current = null;
						}}>
						{photoUrl(name) && (
							<img src={photoUrl(name)} alt={t("hub.gallery_photo_n", { n: i + 1, total: value.length })} loading="lazy" decoding="async" draggable={false} />
						)}
						<MediaTools
							index={i}
							count={value.length}
							removeLabel={t("editor.photo_remove")}
							onMove={(to) => move(i, to)}
							onRemove={() => set(value.filter((x) => x !== name))}
						/>
					</figure>
				))}
				<button type="button" id={id} class="photo-add" disabled={!!busy} aria-busy={!!busy} onClick={pick}>
					<Icon name={busy ? "upload" : "plus"} size={20} />
					<span aria-live="polite">{busy ? busyText(busy) : t("editor.photos_add")}</span>
				</button>
			</div>
			<span class="hint">{t("editor.photos_hint")}</span>
			{picker}
		</>
	);
}
