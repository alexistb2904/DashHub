import type { ComponentChildren } from "preact";
import { useEffect, useRef, useState } from "preact/hooks";
import { t } from "../../core/i18n";
import { Icon } from "../../core/icons";
import { api, say } from "../../core/store";
import { Modal } from "../controls/ui";

type Sound = { name: string; label: string; size: number };
type Found = { path: string; title: string; url: string };
type View = "mine" | "get";

const BASE = "/p/soundboard";
const IDEAS = ["meme", "airhorn", "bruh", "anime", "minecraft", "discord"];
const bytes = (n: number) => (n < 1048576 ? t("sounds.kb", { n: Math.max(1, Math.round(n / 1024)) }) : t("sounds.mb", { n: (n / 1048576).toFixed(1) }));
const kind = (name: string) => (name.split(".").pop() ?? "").toUpperCase();

function usePreview() {
	const audio = useRef<HTMLAudioElement | null>(null);
	const [playing, setPlaying] = useState("");
	const [progress, setProgress] = useState(0);
	useEffect(() => () => audio.current?.pause(), []);
	const toggle = (id: string, url: string) => {
		audio.current?.pause();
		if (playing === id) return setPlaying("");
		const el = new Audio(url);
		const end = () => setPlaying((now) => (now === id ? "" : now));
		el.onended = el.onerror = end;
		el.ontimeupdate = () => setProgress(el.duration ? el.currentTime / el.duration : 0);
		audio.current = el;
		setProgress(0);
		setPlaying(id);
		void el.play().catch(end);
	};
	return { playing, progress, toggle };
}

function Key({ on, label, onClick }: { on: boolean; label: string; onClick: () => void }) {
	const action = t(on ? "sounds.stop" : "sounds.listen");
	return (
		<button type="button" class={`sm-key${on ? " on" : ""}`} aria-pressed={on} title={action} aria-label={`${action} ${label}`} onClick={onClick}>
			<Icon name={on ? "stop" : "play"} size={18} />
		</button>
	);
}

function Empty({ icon, title, hint, children }: { icon: string; title: string; hint?: string; children?: ComponentChildren }) {
	return (
		<div class="mk-empty" role="status">
			<span class="mk-empty-disc">
				<Icon name={icon} size={26} />
			</span>
			<p class="mk-empty-title">{title}</p>
			{hint && <p class="mk-empty-hint">{hint}</p>}
			{children}
		</div>
	);
}

function Ghosts() {
	return (
		<ul class="sm-list" aria-hidden="true">
			{[0, 1, 2, 3].map((i) => (
				<li key={i} class="sm-row sm-get mk-ghost">
					<span class="sm-key" />
					<div class="mk-main">
						<span class="mk-bar" />
					</div>
				</li>
			))}
		</ul>
	);
}

function NameInput({ value, onInput, onCancel }: { value: string; onInput: (text: string) => void; onCancel: () => void }) {
	const box = useRef<HTMLInputElement>(null);
	useEffect(() => box.current?.select(), []);
	return (
		<input
			ref={box}
			type="text"
			value={value}
			maxLength={80}
			spellcheck={false}
			aria-label={t("sounds.new_name")}
			autoFocus
			onInput={(e) => onInput(e.currentTarget.value)}
			onKeyDown={(e) => e.key === "Escape" && (e.preventDefault(), e.stopPropagation(), onCancel())}
		/>
	);
}

function Head({ title, hint }: { title: string; hint: string }) {
	return (
		<header class="sm-head">
			<h3>{title}</h3>
			<p>{hint}</p>
		</header>
	);
}

function Mine({ sounds, reload, go }: { sounds: Sound[] | null; reload: () => Promise<void>; go: (view: View) => void }) {
	const [needle, setNeedle] = useState("");
	const [picked, setPicked] = useState<string[]>([]);
	const [renaming, setRenaming] = useState<{ name: string; text: string } | null>(null);
	const [confirm, setConfirm] = useState(false);
	const [busy, setBusy] = useState(false);
	const last = useRef(-1);
	const { playing, progress, toggle } = usePreview();
	const shown = (sounds ?? []).filter((s) => s.label.toLowerCase().includes(needle.trim().toLowerCase()));
	const chosen = picked.filter((name) => sounds?.some((s) => s.name === name));
	const all = !!shown.length && shown.every((s) => chosen.includes(s.name));
	const run = async (job: () => Promise<unknown>) => {
		setBusy(true);
		try {
			await job();
			await reload();
		} catch (e) {
			say((e as Error).message);
		} finally {
			setBusy(false);
		}
	};
	const rename = () =>
		renaming &&
		run(async () => {
			await api("POST", `${BASE}/rename`, { name: renaming.name, to: renaming.text });
			setRenaming(null);
		});
	const remove = () =>
		run(async () => {
			await api("POST", `${BASE}/remove`, { names: chosen });
			say(t(chosen.length > 1 ? "sounds.n_deleted" : "sounds.one_deleted", { n: chosen.length }));
			setPicked([]);
			setConfirm(false);
		});
	const pick = (index: number, on: boolean, range: boolean) => {
		const names = shown.map((s) => s.name);
		const span = range && last.current >= 0 ? names.slice(Math.min(last.current, index), Math.max(last.current, index) + 1) : [names[index]];
		last.current = index;
		setConfirm(false);
		setPicked((now) => (on ? [...new Set([...now, ...span])] : now.filter((name) => !span.includes(name))));
	};
	return (
		<>
			<Head title={t("sounds.mine")} hint={t("sounds.mine_hint")} />
			{sounds && !!sounds.length && (
				<>
					<form class="mk-search" role="search" onSubmit={(e) => e.preventDefault()}>
						<Icon name="search" size={18} />
						<input
							type="search"
							value={needle}
							spellcheck={false}
							autoComplete="off"
							aria-label={t("sounds.filter")}
							placeholder={t("sounds.filter")}
							onInput={(e) => setNeedle(e.currentTarget.value)}
						/>
					</form>
					<div class={`sm-bulk${chosen.length ? " on" : ""}`} role="toolbar" aria-label={t("sounds.selection")}>
						<label class="sm-all">
							<input
								type="checkbox"
								checked={all}
								disabled={!shown.length}
								ref={(el) => {
									if (el) el.indeterminate = !!chosen.length && !all;
								}}
								onChange={(e) =>
									setPicked(
										e.currentTarget.checked
											? [...new Set([...chosen, ...shown.map((s) => s.name)])]
											: chosen.filter((name) => !shown.some((s) => s.name === name))
									)
								}
							/>
							<span>
								{chosen.length
									? t(chosen.length > 1 ? "sounds.n_selected" : "sounds.one_selected", { n: chosen.length })
									: t(sounds.length > 1 ? "sounds.n_sounds" : "sounds.one_sound", { n: sounds.length })}
							</span>
						</label>
						{!!chosen.length &&
							(confirm ? (
								<span class="sm-confirm">
									<span>{t(chosen.length > 1 ? "sounds.delete_confirm_many" : "sounds.delete_confirm_one", { n: chosen.length })}</span>
									<button type="button" class="btn small" disabled={busy} onClick={() => setConfirm(false)}>
										{t("setup.cancel")}
									</button>
									<button type="button" class="btn small danger" disabled={busy} onClick={remove}>
										{t("sounds.delete_now")}
									</button>
								</span>
							) : (
								<span class="sm-confirm">
									<button type="button" class="btn ghost small" onClick={() => setPicked([])}>
										{t("sounds.deselect")}
									</button>
									<button type="button" class="btn small danger" onClick={() => setConfirm(true)}>
										<Icon name="trash" size={16} />
										{t("sounds.delete_n", { n: chosen.length })}
									</button>
								</span>
							))}
					</div>
				</>
			)}
			<div class="sm-scroll">
				{!sounds ? (
					<Ghosts />
				) : !sounds.length ? (
					<Empty icon="music" title={t("sounds.empty_title")} hint={t("sounds.empty_hint")}>
						<button type="button" class="btn primary" onClick={() => go("get")}>
							<Icon name="download" size={16} />
							{t("sounds.get_some")}
						</button>
					</Empty>
				) : !shown.length ? (
					<Empty icon="search" title={t("sounds.no_match")} />
				) : (
					<ul class="sm-list">
						{shown.map((s, i) => (
							<li
								key={s.name}
								class={`sm-row${chosen.includes(s.name) ? " on" : ""}${playing === s.name ? " playing" : ""}`}
								style={{ "--p": playing === s.name ? progress : 0 }}>
								<input type="checkbox" aria-label={s.label} checked={chosen.includes(s.name)} onClick={(e) => pick(i, e.currentTarget.checked, e.shiftKey)} />
								<Key on={playing === s.name} label={s.label} onClick={() => toggle(s.name, `${BASE}/file?name=${encodeURIComponent(s.name)}`)} />
								{renaming?.name === s.name ? (
									<form
										class="sm-rename"
										onSubmit={(e) => {
											e.preventDefault();
											void rename();
										}}>
										<NameInput value={renaming.text} onInput={(text) => setRenaming({ name: s.name, text })} onCancel={() => setRenaming(null)} />
										<button type="button" class="btn small" onClick={() => setRenaming(null)}>
											{t("setup.cancel")}
										</button>
										<button type="submit" class="btn small primary" disabled={busy || !renaming.text.trim()}>
											{t("editor.save")}
										</button>
									</form>
								) : (
									<>
										<div class="sm-text" onDblClick={() => setRenaming({ name: s.name, text: s.label })}>
											<span class="sm-name" title={s.name}>
												{s.label}
											</span>
											<span class="sm-meta">
												{bytes(s.size)} · {kind(s.name)}
											</span>
										</div>
										<button
											type="button"
											class="btn ghost small sm-act"
											aria-label={`${t("sounds.rename")} ${s.label}`}
											onClick={() => setRenaming({ name: s.name, text: s.label })}>
											{t("sounds.rename")}
										</button>
									</>
								)}
							</li>
						))}
					</ul>
				)}
			</div>
		</>
	);
}

function Get({ reload, have }: { reload: () => Promise<void>; have: Sound[] | null }) {
	const [query, setQuery] = useState("");
	const [asked, setAsked] = useState("");
	const [found, setFound] = useState<Found[] | null>(null);
	const [more, setMore] = useState(false);
	const [page, setPage] = useState(1);
	const [error, setError] = useState("");
	const [loading, setLoading] = useState(false);
	const [adding, setAdding] = useState<string[]>([]);
	const [added, setAdded] = useState<string[]>([]);
	const { playing, progress, toggle } = usePreview();
	const look = async (q: string, next: number) => {
		setLoading(true);
		setError("");
		try {
			const res = await api<{ results: Found[]; more: boolean }>("GET", `${BASE}/find?q=${encodeURIComponent(q)}&page=${next}`);
			setFound((now) => (next === 1 ? res.results : [...(now ?? []), ...res.results.filter((r) => !now?.some((f) => f.path === r.path))]));
			setMore(res.more);
			setPage(next);
			setAsked(q);
		} catch (e) {
			setError((e as Error).message);
		} finally {
			setLoading(false);
		}
	};
	useEffect(() => void look("", 1), []);
	const add = async (f: Found) => {
		setAdding((now) => [...now, f.path]);
		try {
			await api("POST", `${BASE}/get`, { path: f.path, title: f.title });
			setAdded((now) => [...now, f.path]);
			await reload();
		} catch (e) {
			say((e as Error).message);
		} finally {
			setAdding((now) => now.filter((p) => p !== f.path));
		}
	};
	const owned = (f: Found) => added.includes(f.path) || (have ?? []).some((s) => s.label.toLowerCase() === f.title.toLowerCase());
	const go = (q: string) => {
		setQuery(q);
		void look(q, 1);
	};
	return (
		<>
			<Head title={t("sounds.get")} hint={t("sounds.get_hint")} />
			<form
				class="mk-search"
				role="search"
				onSubmit={(e) => {
					e.preventDefault();
					go(query.trim());
				}}>
				<Icon name="search" size={18} />
				<input
					type="search"
					value={query}
					spellcheck={false}
					autoComplete="off"
					aria-label={t("sounds.search")}
					placeholder={t("sounds.search")}
					onInput={(e) => setQuery(e.currentTarget.value)}
				/>
			</form>
			<div class="chips sm-ideas" role="group" aria-label={t("sounds.ideas")}>
				{IDEAS.map((idea) => (
					<button type="button" key={idea} class={`chip${asked === idea ? " on" : ""}`} onClick={() => go(idea)}>
						{idea}
					</button>
				))}
			</div>
			<div class="mk-section-head">
				<h4>{asked ? t("sounds.results_for", { q: asked }) : t("sounds.popular")}</h4>
				{!!found?.length && <span class="count">{found.length}</span>}
			</div>
			<div class="sm-scroll" aria-busy={loading}>
				{error ? (
					<Empty icon="wifi-off" title={error}>
						<button type="button" class="btn" onClick={() => look(asked, 1)}>
							<Icon name="refresh" size={16} />
							{t("editor.market_retry")}
						</button>
					</Empty>
				) : !found ? (
					<Ghosts />
				) : !found.length ? (
					<Empty icon="search" title={t("sounds.nothing_found")} hint={t("sounds.nothing_found_hint")} />
				) : (
					<>
						<ul class="sm-list">
							{found.map((f) => (
								<li key={f.path} class={`sm-row sm-get${playing === f.path ? " playing" : ""}`} style={{ "--p": playing === f.path ? progress : 0 }}>
									<Key on={playing === f.path} label={f.title} onClick={() => toggle(f.path, f.url)} />
									<div class="sm-text">
										<span class="sm-name" title={f.title}>
											{f.title}
										</span>
									</div>
									{owned(f) ? (
										<span class="sm-added">
											<Icon name="check" size={14} />
											{t("sounds.added")}
										</span>
									) : (
										<button type="button" class="btn small" disabled={adding.includes(f.path)} onClick={() => add(f)}>
											<Icon name="download" size={16} />
											{t(adding.includes(f.path) ? "sounds.adding" : "sounds.add")}
										</button>
									)}
								</li>
							))}
						</ul>
						{more && (
							<button type="button" class="btn sm-more" disabled={loading} onClick={() => look(asked, page + 1)}>
								{t(loading ? "sounds.loading" : "sounds.more")}
							</button>
						)}
					</>
				)}
			</div>
		</>
	);
}

export function SoundManager({ onClose }: { onClose: () => void }) {
	const [view, setView] = useState<View>("mine");
	const [sounds, setSounds] = useState<Sound[] | null>(null);
	const reload = async () => {
		try {
			setSounds(await api<Sound[]>("GET", `${BASE}/library`));
		} catch (e) {
			setSounds([]);
			say((e as Error).message);
		}
	};
	useEffect(() => void reload(), []);
	const tabs: [View, string, string][] = [
		["mine", "sounds.mine", "music"],
		["get", "sounds.get", "download"],
	];
	return (
		<Modal
			title={t("sounds.manager")}
			wide
			onClose={onClose}
			actions={
				<a class="btn ghost small" href="https://www.myinstants.com" target="_blank" rel="noopener noreferrer">
					<Icon name="external" size={15} />
					MyInstants
				</a>
			}
			footer={<span class="hint">{t(view === "mine" ? "sounds.buttons_hint" : "sounds.source")}</span>}>
			<div class="sm">
				<nav class="ext-list sm-nav" role="tablist" aria-orientation="vertical" aria-label={t("sounds.manager")}>
					{tabs.map(([id, label, icon]) => (
						<button key={id} type="button" role="tab" aria-selected={view === id} class={`ext-row${view === id ? " on" : ""}`} onClick={() => setView(id)}>
							<Icon name={icon} size={18} />
							<span class="ext-name">{t(label)}</span>
							{id === "mine" && sounds && <span class="tag">{sounds.length}</span>}
						</button>
					))}
					<button
						type="button"
						class="btn ghost sm-folder"
						onClick={() => api("POST", "/api/admin/run", { actions: [{ do: "soundboard.folder" }] }).catch((e) => say(e.message))}>
						<Icon name="folder" size={16} />
						{t("sounds.open_folder")}
					</button>
				</nav>
				<section class="sm-pane" role="tabpanel">
					{view === "mine" ? <Mine sounds={sounds} reload={reload} go={setView} /> : <Get reload={reload} have={sounds} />}
				</section>
			</div>
		</Modal>
	);
}
