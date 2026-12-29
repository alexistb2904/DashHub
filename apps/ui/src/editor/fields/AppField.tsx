import type { ComponentChildren } from "preact";
import { useEffect, useState } from "preact/hooks";
import { t } from "../../core/i18n";
import { Icon } from "../../core/icons";
import { api, say } from "../../core/store";
import { Modal } from "../ui";
import type { Change } from "./Fields";

export type App = { name: string; path: string; process: string; title?: string; exe?: string };
export const appIconUrl = (path = "", process = "", name = "") => `/api/admin/app-icon?${new URLSearchParams({ path, process, ...(name ? { name } : {}) })}`;

export function AppBadge({ exe, name, process }: { exe?: string; name: string; process?: string }) {
	const [failed, setFailed] = useState(false);
	useEffect(() => setFailed(false), [exe, process]);
	return (
		<span class="app-badge">
			{((exe && /\.(exe|desktop)$/i.test(exe)) || process) && !failed ? (
				<img src={appIconUrl(exe, process)} width={24} height={24} alt="" loading="lazy" onError={() => setFailed(true)} />
			) : name ? (
				name.slice(0, 1).toUpperCase()
			) : (
				<Icon name="app" size={16} />
			)}
		</span>
	);
}

type AppTab = "running" | "installed";

export function AppPicker({
	value,
	open = true,
	initialTab = "running",
	onPick,
	onClose,
	footer,
	busy,
	error,
}: {
	value?: string;
	open?: boolean;
	initialTab?: AppTab;
	onPick: (app: App) => void;
	onClose: () => void;
	footer?: ComponentChildren;
	busy?: boolean;
	error?: string;
}) {
	const [apps, setApps] = useState<{ running: App[]; installed: App[] } | null>(null);
	const [tab, setTab] = useState<AppTab>(initialTab);
	const [query, setQuery] = useState("");
	const [loadError, setLoadError] = useState("");
	useEffect(() => {
		if (!open) return;
		api<{ running: App[]; installed: App[] }>("GET", "/api/admin/apps")
			.then((found) => {
				setApps(found);
				setLoadError("");
			})
			.catch((e) => setLoadError(e.message));
	}, [open]);
	if (!open) return null;
	const q = query.trim().toLowerCase();
	const list = (apps?.[tab] ?? []).filter((a) => !q || `${a.name} ${a.title ?? ""} ${a.process}`.toLowerCase().includes(q));
	return (
		<Modal title={t("editor.choose_an_app")} onClose={onClose} footer={footer}>
			<div class="segmented" role="tablist">
				{(
					[
						["running", t("editor.open")],
						["installed", t("editor.installed")],
					] as const
				).map(([id, label]) => (
					<button type="button" key={id} role="tab" aria-selected={tab === id} class={tab === id ? "on" : ""} onClick={() => setTab(id)}>
						{label}
						{apps && <span class="count">{apps[id].length}</span>}
					</button>
				))}
			</div>
			<input
				class="search"
				autofocus
				placeholder={t("editor.search_apps")}
				aria-label={t("editor.search_apps")}
				value={query}
				onInput={(e) => setQuery(e.currentTarget.value)}
				onKeyDown={(e) => !busy && !e.isComposing && e.key === "Enter" && list[0] && onPick(list[0])}
			/>
			{(error || loadError) && (
				<p class="hint warn" role="alert">
					{error || loadError}
				</p>
			)}
			{busy && (
				<p class="hint" role="status">
					{t("editor.loading")}
				</p>
			)}
			<ul class="picklist">
				{!apps && !loadError && <li class="pick-empty">{t("editor.looking_for_apps")}</li>}
				{list.map((a) => (
					<li key={a.path}>
						<button type="button" class={`pickrow${a.path === value ? " on" : ""}`} disabled={busy} onClick={() => onPick(a)}>
							<AppBadge exe={a.exe || a.path} name={a.name} process={a.process} />
							<span class="picker-text">
								<span>{a.name}</span>
								<span class="picker-sub">{a.title || a.process}</span>
							</span>
						</button>
					</li>
				))}
				{apps && !list.length && <li class="pick-empty">{t(q || tab === "installed" ? "editor.no_app_matches" : "editor.no_apps_are_open_right_now")}</li>}
			</ul>
		</Modal>
	);
}

export function AppField({ value, process, onChange }: { value: string; process: string; onChange: Change }) {
	const [open, setOpen] = useState(false);
	const pick = (app: Pick<App, "path" | "process">) => {
		onChange({ path: app.path, process: app.process, args: "" });
		setOpen(false);
	};
	const browse = async () => {
		const out = await api("POST", "/api/admin/browse").catch((e) => (say(e.message), null));
		if (out?.path) pick(out);
	};
	const name = (process || value.split(/[\\/]/).pop() || "").replace(/\.(exe|lnk)$/i, "");
	return (
		<>
			<button type="button" class="picker" title={value || undefined} onClick={() => setOpen(true)}>
				<AppBadge exe={value} name={name} process={process} />
				<span class="picker-text">
					<span>{name || t("editor.choose_an_app")}</span>
				</span>
				<Icon name="chevron-right" size={14} />
			</button>
			<AppPicker
				open={open}
				value={value}
				onPick={pick}
				onClose={() => setOpen(false)}
				footer={
					<>
						<span class="hint">{t("editor.cant_find_your_app")}</span>
						<button type="button" class="btn" onClick={browse}>
							<Icon name="folder" size={16} />
							{t("editor.browse_this_pc")}
						</button>
					</>
				}
			/>
		</>
	);
}

export function ProcessField({ value, set, title = t("editor.choose_a_process") }: { value: string; set: (v: string) => void; title?: string }) {
	const [open, setOpen] = useState(false);
	const [list, setList] = useState<{ name: string; count: number; exe?: string }[] | null>(null);
	const [query, setQuery] = useState("");
	useEffect(() => {
		if (open)
			api("GET", "/api/admin/processes")
				.then(setList)
				.catch((e) => say(e.message));
	}, [open]);
	const pick = (v: string) => {
		set(v);
		setOpen(false);
	};
	const q = query.trim();
	const shown = (list ?? []).filter((p) => !q || p.name.toLowerCase().includes(q.toLowerCase()));
	return (
		<>
			<button type="button" class="picker" onClick={() => setOpen(true)}>
				<span class="app-badge">
					<Icon name="cpu" size={16} />
				</span>
				<span class="picker-text">
					<span>{value || title}</span>
				</span>
				<Icon name="chevron-right" size={14} />
			</button>
			{open && (
				<Modal title={title} onClose={() => setOpen(false)}>
					<input
						class="search"
						autofocus
						placeholder={t("editor.search_or_type_a_name_like")}
						aria-label={t("editor.search_processes")}
						value={query}
						onInput={(e) => setQuery(e.currentTarget.value)}
						onKeyDown={(e) => e.key === "Enter" && q && pick(q)}
					/>
					<ul class="picklist">
						{q && !shown.some((p) => p.name.toLowerCase() === q.toLowerCase()) && (
							<li>
								<button type="button" class="pickrow" onClick={() => pick(q)}>
									<span class="app-badge">
										<Icon name="plus" size={16} />
									</span>
									<span class="picker-text">
										<span>{t("editor.use_value", { value: q })}</span>
										<span class="picker-sub">{t("editor.this_process_isnt_running_right_now")}</span>
									</span>
								</button>
							</li>
						)}
						{!list && <li class="pick-empty">{t("editor.reading_processes")}</li>}
						{shown.map((p) => (
							<li key={p.name}>
								<button type="button" class={`pickrow${p.name === value ? " on" : ""}`} onClick={() => pick(p.name)}>
									<AppBadge exe={p.exe} name={p.name} />
									<span class="picker-text">
										<span>{p.name}</span>
									</span>
									{p.count > 1 && <span class="count">{p.count}</span>}
								</button>
							</li>
						))}
					</ul>
				</Modal>
			)}
		</>
	);
}
