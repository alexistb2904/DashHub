import { useEffect, useMemo, useRef, useState } from "preact/hooks";
import { photoUrl } from "../../core/appearance";
import { t } from "../../core/i18n";
import { Icon } from "../../core/icons";
import { api, say, type Field } from "../../core/store";
import { AppBadge, AppPicker } from "./AppField";
import { CoverImg, GameEditor } from "./GameEditor";
import { usePhotoUpload } from "./PhotoField";
import { Modal } from "../ui";

type Program = { id: string; name: string; path: string; process: string; cover: string };
type Lib = { id: string; name: string; sources: string[]; programs: Program[]; hidden: string[] };
type Game = { id: string; name: string; source: string; fit?: string; art?: string };
type Data = { libraries: Lib[]; games: Game[] };

const SOURCES = ["steam", "shortcut", "epic", "gog", "xbox", "heroic", "lutris", "riot", "battlenet", "ea", "ubisoft", "amazon", "itch", "rockstar"];
const hex = (n: number) => [...crypto.getRandomValues(new Uint8Array(n))].map((b) => b.toString(16).padStart(2, "0")).join("");
const pid = (p: Program) => `custom:${p.id}`;
const coverRoute = (id: string, v?: string) => `/p/games/cover?id=${encodeURIComponent(id)}${v ? `&v=${v}` : ""}`;

// A cover just uploaded is one of DashHub's photos; once saved, the library keeps its own copy and serves it.
function useCover(p: Program | undefined, fallback: string) {
	const [broken, setBroken] = useState<string[]>([]);
	useEffect(() => setBroken([]), [p?.cover]);
	const tries = [p?.cover ? photoUrl(p.cover) : undefined, p?.cover ? coverRoute(pid(p)) : undefined, fallback].filter((x): x is string => !!x && !broken.includes(x));
	return [tries[0], () => tries[0] && setBroken((b) => [...b, tries[0]!])] as const;
}

function gamesOf(lib: Lib, games: Game[], programsOnly: boolean): Game[] {
	const programs = lib.programs.map((p) => games.find((g) => g.id === pid(p)) ?? { id: pid(p), name: p.name, source: "custom", fit: p.cover ? undefined : "logo" });
	return [...programs, ...games.filter((g) => g.source !== "custom" && !programsOnly && lib.sources.includes(g.source))];
}

export function GameLibrariesField({ field: f, value, set }: { field: Field & { programs?: boolean }; value: string[]; set: (v: string[]) => void }) {
	const base = f.url ?? "/p/games";
	const [data, setData] = useState<Data | null>(null);
	const [open, setOpen] = useState(false);
	const load = () =>
		api<Data>("GET", `${base}/libraries`)
			.then(setData)
			.catch((e) => say(e.message));
	useEffect(() => void load(), [base]);
	const libs = data?.libraries ?? [];
	const chosen = value.filter((id) => libs.some((l) => l.id === id));
	return (
		<div class="field">
			<span class="label">{f.label}</span>
			{libs.length > 0 ? (
				<span class="chips">
					{libs.map((l) => {
						const on = chosen.includes(l.id);
						const n = gamesOf(l, data!.games, !!f.programs).filter((g) => !l.hidden.includes(g.id)).length;
						return (
							<button
								type="button"
								key={l.id}
								class={`chip${on ? " on" : ""}`}
								aria-pressed={on}
								onClick={() => set(on ? chosen.filter((x) => x !== l.id) : [...chosen, l.id])}>
								{l.name}
								<span class="chip-sub">{n}</span>
							</button>
						);
					})}
				</span>
			) : (
				data && <span class="hint">{t("games.no_library_yet")}</span>
			)}
			<div class="row">
				<button type="button" class="btn" disabled={!data} onClick={() => setOpen(true)}>
					<Icon name="layers" size={16} />
					{t("games.manage_libraries")}
				</button>
			</div>
			{libs.length > 0 && <span class="hint">{f.help ?? t("games.none_picked_means_all")}</span>}
			{open && data && (
				<LibraryManager
					base={base}
					data={data}
					programsOnly={!!f.programs}
					onClose={() => setOpen(false)}
					onEdited={load}
					onSaved={(next, made) => {
						setData(next);
						const kept = chosen.filter((id) => next.libraries.some((l) => l.id === id));
						set(made && !kept.length && next.libraries.some((l) => l.id === made) ? [made] : kept);
						setOpen(false);
						say(t("games.libraries_saved"));
					}}
				/>
			)}
		</div>
	);
}

function LibraryManager({
	base,
	data,
	programsOnly,
	onClose,
	onEdited,
	onSaved,
}: {
	base: string;
	data: Data;
	programsOnly: boolean;
	onClose: () => void;
	onEdited: () => void;
	onSaved: (d: Data, made?: string) => void;
}) {
	const [libs, setLibs] = useState<Lib[]>(() => structuredClone(data.libraries));
	const [sel, setSel] = useState<string | null>(data.libraries[0]?.id ?? null);
	const [saving, setSaving] = useState(false);
	const [made, setMade] = useState<string>();
	const [editing, setEditing] = useState<string | null>(null);
	const dirty = JSON.stringify(libs) !== JSON.stringify(data.libraries);
	const lib = libs.find((l) => l.id === sel) ?? null;
	const patch = (next: Partial<Lib>) => setLibs((all) => all.map((l) => (l.id === sel ? { ...l, ...next } : l)));
	const create = () => {
		const names = new Set(libs.map((l) => l.name));
		const stem = t(programsOnly ? "games.new_program_library_name" : "games.new_library_name");
		let name = stem;
		for (let n = 2; names.has(name); n++) name = `${stem} ${n}`;
		const id = hex(4);
		setLibs((all) => [...all, { id, name, sources: [], programs: [], hidden: [] }]);
		setSel(id);
		setMade(id);
	};
	const remove = () => {
		const at = libs.findIndex((l) => l.id === sel);
		const rest = libs.filter((l) => l.id !== sel);
		setLibs(rest);
		setSel(rest[Math.min(at, rest.length - 1)]?.id ?? null);
	};
	const save = async () => {
		setSaving(true);
		try {
			onSaved(await api<Data>("POST", `${base}/libraries`, { libraries: libs }), made);
		} catch (e) {
			say((e as Error).message);
		} finally {
			setSaving(false);
		}
	};
	return (
		<Modal
			title={t("games.manage_libraries")}
			wide
			class="gl-modal"
			onClose={onClose}
			footer={
				<>
					{dirty && <span class="hint">{t("games.unsaved_changes")}</span>}
					<button type="button" class="btn ghost" onClick={onClose}>
						{t("games.cancel")}
					</button>
					<button type="button" class="btn primary" disabled={!dirty || saving} aria-busy={saving} onClick={save}>
						<Icon name="check" size={16} />
						{t("games.save")}
					</button>
				</>
			}>
			<div class="gl-layout">
				<nav class="gl-list" aria-label={t("games.libraries")}>
					<ul>
						{libs.map((l) => (
							<li key={l.id}>
								<button type="button" class={`gl-item${l.id === sel ? " on" : ""}`} aria-current={l.id === sel} onClick={() => setSel(l.id)}>
									<span class="gl-item-name">{l.name || t("games.new_library_name")}</span>
									<span class="gl-item-count">{gamesOf(l, data.games, programsOnly).filter((g) => !l.hidden.includes(g.id)).length}</span>
								</button>
							</li>
						))}
					</ul>
					<button type="button" class="btn dashed gl-new" onClick={create}>
						<Icon name="plus" size={16} />
						{t("games.new_library")}
					</button>
				</nav>
				{lib ? (
					<LibraryEditor key={lib.id} lib={lib} games={data.games} programsOnly={programsOnly} patch={patch} remove={remove} edit={setEditing} />
				) : (
					<div class="gl-empty">
						<Icon name={programsOnly ? "app" : "gamepad"} size={32} />
						<p>{t(programsOnly ? "games.no_program_library_yet_long" : "games.no_library_yet_long")}</p>
						<button type="button" class="btn primary" onClick={create}>
							<Icon name="plus" size={16} />
							{t("games.new_library")}
						</button>
					</div>
				)}
			</div>
			{editing && <GameEditor base={base} start={editing} onClose={() => setEditing(null)} onSaved={onEdited} />}
		</Modal>
	);
}

function LibraryEditor({
	lib,
	games,
	programsOnly,
	patch,
	remove,
	edit,
}: {
	lib: Lib;
	games: Game[];
	programsOnly: boolean;
	patch: (p: Partial<Lib>) => void;
	remove: () => void;
	edit: (id: string) => void;
}) {
	const [picking, setPicking] = useState<string | null>(null);
	const [query, setQuery] = useState("");
	const name = useRef<HTMLInputElement>(null);
	useEffect(() => {
		if (!lib.name || /\d$/.test(lib.name) || lib.name === t("games.new_library_name") || lib.name === t("games.new_program_library_name")) name.current?.select();
	}, []);
	const counts = useMemo(() => Object.fromEntries(SOURCES.map((s) => [s, games.filter((g) => g.source === s).length])), [games]);
	const sources = SOURCES.filter((s) => counts[s] > 0 || lib.sources.includes(s));
	const all = gamesOf(lib, games, programsOnly);
	const hidden = new Set(lib.hidden);
	const q = query.trim().toLowerCase();
	const shown = all.filter((g) => !q || g.name.toLowerCase().includes(q));
	const setProgram = (id: string, next: Partial<Program>) => patch({ programs: lib.programs.map((p) => (p.id === id ? { ...p, ...next } : p)) });
	const pick = (app: { name: string; path: string; process: string; exe?: string }) => {
		const program = {
			name:
				app.name ||
				app.path
					.split(/[\\/]/)
					.pop()!
					.replace(/\.(exe|lnk|desktop|app)$/i, ""),
			path: app.path,
			process: app.process ?? "",
		};
		if (picking === "new") patch({ programs: [...lib.programs, { id: hex(6), cover: "", ...program }] });
		else if (picking) setProgram(picking, { path: program.path, process: program.process });
		setPicking(null);
	};
	const browse = async () => {
		const out = await api("POST", "/api/admin/browse").catch((e) => (say(e.message), null));
		if (out?.path) pick({ name: "", path: out.path, process: out.process });
	};
	const addLink = () => {
		patch({ programs: [...lib.programs, { id: hex(6), name: "", path: "", process: "", cover: "" }] });
		setPicking(null);
	};
	return (
		<div class="gl-edit">
			<header class="gl-head">
				<input ref={name} class="gl-name" aria-label={t("games.library_name")} value={lib.name} maxLength={60} onInput={(e) => patch({ name: e.currentTarget.value })} />
				<button type="button" class="mini danger" title={t("games.delete_library")} aria-label={t("games.delete_library")} onClick={remove}>
					<Icon name="trash" size={16} />
				</button>
			</header>

			{!programsOnly && (
				<section class="gl-section">
					<h3>{t("games.games_from")}</h3>
					{sources.length ? (
						<span class="chips">
							{sources.map((s) => {
								const on = lib.sources.includes(s);
								return (
									<button
										type="button"
										key={s}
										class={`chip${on ? " on" : ""}`}
										aria-pressed={on}
										onClick={() => patch({ sources: on ? lib.sources.filter((x) => x !== s) : SOURCES.filter((x) => x === s || lib.sources.includes(x)) })}>
										{t(`games.source_${s}`)}
										<span class="chip-sub">{counts[s]}</span>
									</button>
								);
							})}
						</span>
					) : (
						<p class="hint">{t("games.no_launcher_found")}</p>
					)}
				</section>
			)}

			<section class="gl-section">
				<h3>{t("games.programs")}</h3>
				{lib.programs.length > 0 && (
					<ul class="gl-programs">
						{lib.programs.map((p) => (
							<ProgramRow
								key={p.id}
								p={p}
								set={(next) => setProgram(p.id, next)}
								choose={() => setPicking(p.id)}
								drop={() => patch({ programs: lib.programs.filter((x) => x.id !== p.id) })}
							/>
						))}
					</ul>
				)}
				<div class="row">
					<button type="button" class="btn dashed" onClick={() => setPicking("new")}>
						<Icon name="plus" size={16} />
						{t("games.add_program")}
					</button>
				</div>
			</section>

			<section class="gl-section">
				<div class="gl-games-head">
					<h3>{t("games.in_this_library")}</h3>
					<span class="hint">
						{t("games.n_shown_n_hidden", { shown: all.filter((g) => !hidden.has(g.id)).length, hidden: all.filter((g) => hidden.has(g.id)).length })}
					</span>
					{all.length > 12 && (
						<input
							type="search"
							class="gl-search"
							placeholder={t("games.search_games")}
							aria-label={t("games.search_games")}
							value={query}
							onInput={(e) => setQuery(e.currentTarget.value)}
						/>
					)}
				</div>
				{all.length ? (
					<ul class="gl-games">
						{shown.map((g) => {
							const off = hidden.has(g.id);
							const program = lib.programs.find((p) => pid(p) === g.id);
							return (
								<li key={g.id}>
									<button
										type="button"
										class={`gl-game${off ? " off" : ""}`}
										aria-label={t(off ? "games.show_game" : "games.hide_game", { name: g.name })}
										title={t(off ? "games.show_game" : "games.hide_game", { name: g.name })}
										onClick={() => patch({ hidden: off ? lib.hidden.filter((x) => x !== g.id) : [...lib.hidden, g.id] })}>
										<Art game={g} program={program} />
										<span class="gl-game-name">{g.name || t("games.program")}</span>
										<span class="gl-eye">
											<Icon name={off ? "eye-off" : "eye"} size={14} />
										</span>
									</button>
									{games.some((x) => x.id === g.id) && (
										<button
											type="button"
											class="gl-pencil"
											aria-label={t("games.edit_game", { name: g.name })}
											title={t("games.edit_game", { name: g.name })}
											onClick={() => edit(g.id)}>
											<Icon name="edit" size={14} />
										</button>
									)}
								</li>
							);
						})}
						{!shown.length && <li class="hint">{t("games.no_game_matches")}</li>}
					</ul>
				) : (
					<p class="hint">{t(programsOnly ? "games.empty_program_library" : "games.empty_library")}</p>
				)}
			</section>

			{picking && (
				<AppPicker
					initialTab="installed"
					onPick={pick}
					onClose={() => setPicking(null)}
					footer={
						<>
							{picking === "new" && (
								<button type="button" class="btn ghost" onClick={addLink}>
									<Icon name="globe" size={16} />
									{t("games.use_a_link")}
								</button>
							)}
							<button type="button" class="btn" onClick={browse}>
								<Icon name="folder" size={16} />
								{t("editor.browse_this_pc")}
							</button>
						</>
					}
				/>
			)}
		</div>
	);
}

function Art({ game, program }: { game: Game; program?: Program }) {
	const [src, fail] = useCover(program, coverRoute(game.id, game.art));
	return (
		<span class="gl-art" aria-hidden="true">
			{src ? <CoverImg key={src} src={src} logo={!program?.cover && game.fit === "logo"} onError={fail} /> : <span>{(game.name || "?").slice(0, 1).toUpperCase()}</span>}
		</span>
	);
}

function ProgramRow({ p, set, choose, drop }: { p: Program; set: (next: Partial<Program>) => void; choose: () => void; drop: () => void }) {
	const { busy, picker, pick } = usePhotoUpload(false, ([name]) => set({ cover: name }));
	const target = useRef<HTMLInputElement>(null);
	useEffect(() => {
		if (!p.path) target.current?.focus();
	}, []);
	const [cover, fail] = useCover(p, "");
	return (
		<li class="gl-program">
			<button
				type="button"
				class={`gl-cover${cover ? "" : " none"}`}
				disabled={!!busy}
				aria-busy={!!busy}
				title={t(cover ? "games.change_cover" : "games.add_cover")}
				aria-label={t(cover ? "games.change_cover" : "games.add_cover")}
				onClick={pick}>
				{cover ? (
					<img key={cover} src={cover} alt="" decoding="async" onError={fail} />
				) : p.path ? (
					<AppBadge exe={p.path} name={p.name} process={p.process} />
				) : (
					<Icon name="image" size={18} />
				)}
				<span class="gl-cover-hint">
					<Icon name={busy ? "upload" : "image"} size={14} />
				</span>
			</button>
			<div class="gl-program-text">
				<input
					aria-label={t("games.program_name")}
					placeholder={t("games.program_name")}
					value={p.name}
					maxLength={120}
					onInput={(e) => set({ name: e.currentTarget.value })}
				/>
				<div class="gl-target">
					<input
						ref={target}
						aria-label={t("games.program_target")}
						placeholder={t("games.program_target_hint")}
						value={p.path}
						onInput={(e) => set({ path: e.currentTarget.value, process: "" })}
					/>
					<button type="button" class="mini" title={t("games.choose_program")} aria-label={t("games.choose_program")} onClick={choose}>
						<Icon name="app" size={16} />
					</button>
				</div>
			</div>
			<div class="gl-program-tools">
				{cover && (
					<button type="button" class="mini" title={t("games.remove_cover")} aria-label={t("games.remove_cover")} onClick={() => set({ cover: "" })}>
						<Icon name="x" size={16} />
					</button>
				)}
				<button type="button" class="mini danger" title={t("games.remove_program")} aria-label={t("games.remove_program")} onClick={drop}>
					<Icon name="trash" size={16} />
				</button>
			</div>
			{picker}
		</li>
	);
}
