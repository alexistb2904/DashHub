import { useEffect, useState } from "preact/hooks";
import { t } from "../../core/i18n";
import { Icon } from "../../core/icons";
import { api, editingServer } from "../../core/store";
import { Modal } from "../ui";

type Folders = { path: string; parent: string | null; folders: { name: string; path: string }[]; photos: number };

export function FolderField({ id, value, set }: { id: string; value: string; set: (v: string) => void }) {
	const [open, setOpen] = useState(false);
	const name = folderName(value);
	return (
		<>
			<button type="button" id={id} class="picker" title={value || undefined} onClick={() => setOpen(true)}>
				<span class="app-badge">
					<Icon name="folder" size={16} />
				</span>
				<span class="picker-text">
					<span>{name || t("editor.folder_choose")}</span>
					{value && name !== value && <span class="picker-sub">{value}</span>}
				</span>
				<Icon name="chevron-right" size={14} />
			</button>
			{open && <FolderDialog start={value} current={value} photos onPick={(path) => (set(path), setOpen(false))} onClose={() => setOpen(false)} />}
		</>
	);
}

export function FoldersField({ id, label, value, set }: { id: string; label: string; value: string[]; set: (v: string[]) => void }) {
	const [open, setOpen] = useState(false);
	return (
		<div id={id} class="folders" role="group" aria-label={label}>
			{value.length > 0 && (
				<ul class="folders-list">
					{value.map((path) => (
						<li key={path} class="folders-row" title={path}>
							<span class="app-badge">
								<Icon name="folder" size={16} />
							</span>
							<span class="picker-text">
								<span>{folderName(path)}</span>
								{folderName(path) !== path && <span class="picker-sub">{path}</span>}
							</span>
							<button
								type="button"
								class="mini danger"
								aria-label={t("editor.remove_name", { name: path })}
								title={t("editor.remove_name", { name: path })}
								onClick={() => set(value.filter((x) => x !== path))}>
								<Icon name="x" size={14} />
							</button>
						</li>
					))}
				</ul>
			)}
			<button type="button" class="btn dashed small" onClick={() => setOpen(true)}>
				<Icon name="plus" size={14} />
				{t("editor.folder_add")}
			</button>
			{open && (
				<FolderDialog
					start=""
					onPick={(path) => {
						if (!value.includes(path)) set([...value, path]);
						setOpen(false);
					}}
					onClose={() => setOpen(false)}
				/>
			)}
		</div>
	);
}

const folderName = (path: string) => path.split(/[\\/]/).filter(Boolean).pop() || path;

export function FolderDialog({
	start,
	current,
	photos,
	onPick,
	onClose,
}: {
	start: string;
	current?: string;
	photos?: boolean;
	onPick: (path: string) => void;
	onClose: () => void;
}) {
	const [here, setHere] = useState<Folders | null>(null);
	const [typed, setTyped] = useState(start);
	const [error, setError] = useState("");
	const go = (path: string) =>
		api<Folders>("GET", `/api/admin/folders?path=${encodeURIComponent(path)}`)
			.then((f) => {
				setHere(f);
				setTyped(f.path);
				return true;
			})
			.catch((e) => (setError(e.message), false));
	const visit = (path: string) => {
		setError("");
		void go(path);
	};
	useEffect(() => {
		// The server's editor runs on a linked PC, whose folders are not the server's: there the path is typed.
		if (!editingServer)
			void go(start).then((ok) => {
				if (!ok && start) void go("");
			});
	}, []);
	const pick = (path: string) => {
		const clean = path.trim();
		if (clean) onPick(clean);
	};
	const chosen = editingServer ? typed.trim() : here?.path;
	return (
		<Modal
			title={t("editor.folder_choose")}
			onClose={onClose}
			footer={
				<>
					{photos && !editingServer && here?.path && (
						<span class="hint" role="status">
							{t(here.photos === 1 ? "editor.folder_one_photo" : "editor.folder_n_photos", { n: here.photos })}
						</span>
					)}
					<button type="button" class="btn primary" disabled={!chosen} onClick={() => chosen && pick(chosen)}>
						<Icon name="check" size={16} />
						{t("editor.folder_use")}
					</button>
				</>
			}>
			<div class="row">
				<input
					class="search"
					autofocus
					spellcheck={false}
					placeholder={t("editor.folder_path_placeholder")}
					aria-label={t("editor.folder_path")}
					value={typed}
					onInput={(e) => setTyped(e.currentTarget.value)}
					onKeyDown={(e) => {
						if (e.isComposing || e.key !== "Enter" || !typed.trim()) return;
						e.preventDefault();
						if (editingServer) pick(typed);
						else visit(typed.trim());
					}}
				/>
				{!editingServer && (
					<button
						type="button"
						class="mini"
						title={t("editor.folder_open")}
						aria-label={t("editor.folder_open")}
						disabled={!typed.trim()}
						onClick={() => visit(typed.trim())}>
						<Icon name="chevron-right" size={16} />
					</button>
				)}
			</div>
			{error && (
				<p class="hint warn" role="alert">
					{error}
				</p>
			)}
			{editingServer ? (
				<p class="hint">{t("editor.folder_on_server")}</p>
			) : (
				<ul class="picklist">
					{!here && !error && <li class="pick-empty">{t("editor.loading")}</li>}
					{here && here.parent !== null && (
						<li>
							<button type="button" class="pickrow" onClick={() => visit(here.parent ?? "")}>
								<span class="app-badge">
									<Icon name="arrow-up" size={16} />
								</span>
								<span class="picker-text">
									<span>{t("editor.folder_up")}</span>
									<span class="picker-sub">{here.parent || t("editor.folder_roots")}</span>
								</span>
							</button>
						</li>
					)}
					{here?.folders.map((f) => (
						<li key={f.path}>
							<button type="button" class={`pickrow${current && f.path === current ? " on" : ""}`} onClick={() => visit(f.path)}>
								<span class="app-badge">
									<Icon name="folder" size={16} />
								</span>
								<span class="picker-text">
									<span>{f.name}</span>
								</span>
								<Icon name="chevron-right" size={14} />
							</button>
						</li>
					))}
					{here && !here.folders.length && <li class="pick-empty">{t("editor.folder_no_subfolders")}</li>}
				</ul>
			)}
		</Modal>
	);
}
