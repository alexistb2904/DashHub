import { useEffect, useMemo, useState } from "preact/hooks";
import { photoUrl } from "../../core/appearance";
import { lang, t } from "../../core/i18n";
import { Icon } from "../../core/icons";
import { api, say, type Field } from "../../core/store";
import { ListField } from "./Fields";
import { usePhotoUpload } from "./PhotoField";
import { Modal, Select, type Option } from "../ui";

type Override = {
	name?: string;
	text?: string;
	note?: string;
	tags?: string[];
	stars?: number;
	match?: string;
	match_name?: string;
	cover?: string;
	wide?: string;
	logo?: string;
	icon?: string;
};
type Game = { id: string; name: string; source: string; fit?: string; art?: string };
type Data = { overrides: Record<string, Override>; games: Game[]; online: boolean };
type Kind = "cover" | "wide" | "logo" | "icon";

const KINDS: Kind[] = ["cover", "wide", "logo", "icon"];
const art = (base: string, id: string, kind: Kind, extra: Record<string, string>) =>
	`${base}/cover?${new URLSearchParams({ id, ...(kind === "cover" ? {} : { [kind]: "1" }), ...extra })}`;
// the same changes in another key order are no change
const flat = (all: Record<string, Override>) =>
	JSON.stringify(
		Object.keys(all)
			.sort()
			.map((id) => [id, Object.entries(all[id]).sort()])
	);
// only the games changed here, null for one put back to automatic
const changes = (draft: Record<string, Override>, saved: Record<string, Override>) =>
	Object.fromEntries(
		[...new Set([...Object.keys(saved), ...Object.keys(draft)])]
			.filter((id) => flat({ [id]: draft[id] ?? {} }) !== flat({ [id]: saved[id] ?? {} }))
			.map((id) => [id, draft[id] ?? null])
	);
const empty = (v: unknown) => v === undefined || v === "" || v === 0 || (Array.isArray(v) && !v.length);

export function GameEditField({ field: f }: { field: Field }) {
	const [open, setOpen] = useState(false);
	return (
		<div class="field">
			<span class="label">{f.label}</span>
			<div class="row">
				<button type="button" class="btn" onClick={() => setOpen(true)}>
					<Icon name="edit" size={16} />
					{t("games.edit_games_open")}
				</button>
			</div>
			{f.help && <span class="hint">{f.help}</span>}
			{open && <GameEditor base={f.url ?? "/p/games"} onClose={() => setOpen(false)} />}
		</div>
	);
}

export function GameEditor({ base, start, onClose, onSaved }: { base: string; start?: string; onClose: () => void; onSaved?: () => void }) {
	const [data, setData] = useState<Data | null>(null);
	const [draft, setDraft] = useState<Record<string, Override>>({});
	const [sel, setSel] = useState<string | null>(null);
	const [query, setQuery] = useState("");
	const [saving, setSaving] = useState(false);
	useEffect(() => {
		api<Data>("GET", `${base}/overrides`)
			.then((d) => {
				setData(d);
				setDraft(structuredClone(d.overrides));
				setSel((d.games.find((g) => g.id === start) ?? d.games[0])?.id ?? null);
			})
			.catch((e) => {
				say(e.message);
				onClose();
			});
	}, [base]);
	const dirty = !!data && flat(draft) !== flat(data.overrides);
	const game = data?.games.find((g) => g.id === sel) ?? null;
	const q = query.trim().toLowerCase();
	const shown = (data?.games ?? []).filter((g) => !q || `${g.name} ${draft[g.id]?.name ?? ""}`.toLowerCase().includes(q));
	const tags = useMemo(() => [...new Set(Object.values(draft).flatMap((o) => o.tags ?? []))], [draft]);
	const patch = (id: string, next: Override) =>
		setDraft((all) => {
			const merged = Object.fromEntries(Object.entries({ ...all[id], ...next }).filter(([, v]) => !empty(v))) as Override;
			const out = { ...all };
			if (Object.keys(merged).length) out[id] = merged;
			else delete out[id];
			return out;
		});
	const save = async () => {
		setSaving(true);
		try {
			await api<Data>("POST", `${base}/overrides`, { overrides: changes(draft, data?.overrides ?? {}) });
			say(t("games.games_saved"));
			onSaved?.();
			onClose();
		} catch (e) {
			say((e as Error).message);
		} finally {
			setSaving(false);
		}
	};
	return (
		<Modal
			title={t("games.edit_games_open")}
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
			{!data ? (
				<p class="hint">{t("editor.loading")}</p>
			) : !data.games.length ? (
				<div class="gl-empty">
					<Icon name="gamepad" size={32} />
					<p>{t("games.no_games_installed")}</p>
				</div>
			) : (
				<div class="gl-layout">
					<nav class="gl-list ge-list" aria-label={t("games.games_list")}>
						<input
							type="search"
							class="gl-search"
							placeholder={t("games.search_games")}
							aria-label={t("games.search_games")}
							value={query}
							onInput={(e) => setQuery(e.currentTarget.value)}
						/>
						<ul>
							{shown.map((g) => (
								<li key={g.id}>
									<button
										type="button"
										class={`gl-item${g.id === sel ? " on" : ""}`}
										aria-current={g.id === sel}
										ref={(el) => {
											if (el && g.id === start && !el.dataset.seen) {
												el.dataset.seen = "1";
												el.scrollIntoView({ block: "nearest" });
											}
										}}
										onClick={() => setSel(g.id)}>
										<Thumb
											src={
												fresh(draft[g.id]?.cover, data.overrides[g.id]?.cover) ??
												art(base, g.id, "cover", {
													...(g.art ? { v: g.art } : {}),
													...(data.overrides[g.id]?.cover && !draft[g.id]?.cover ? { auto: "1" } : {}),
												})
											}
											logo={g.fit === "logo" && !draft[g.id]?.cover}
										/>
										<span class="gl-item-name">{draft[g.id]?.name || g.name}</span>
										{draft[g.id] && <span class="ge-dot" title={t("games.game_changed")} aria-label={t("games.game_changed")} />}
									</button>
								</li>
							))}
							{!shown.length && <li class="hint">{t("games.no_game_matches")}</li>}
						</ul>
					</nav>
					{game && (
						<GameForm
							key={game.id}
							base={base}
							game={game}
							saved={data.overrides[game.id] ?? {}}
							mine={draft[game.id] ?? {}}
							online={data.online}
							tags={tags}
							patch={(next) => patch(game.id, next)}
							reset={() => setDraft((all) => Object.fromEntries(Object.entries(all).filter(([id]) => id !== game.id)))}
						/>
					)}
				</div>
			)}
		</Modal>
	);
}

// a picture picked but not saved yet
const fresh = (mine?: string, saved?: string) => (mine && mine !== saved ? photoUrl(mine) : undefined);

// A Microsoft Store game or a program may come with a square logo or a real poster: the picture itself tells, as in the hub's Cover.
export function CoverImg({ src, logo, onError }: { src: string; logo?: boolean; onError: () => void }) {
	const [shape, setShape] = useState(logo ? "wait" : "");
	return (
		<img
			class={shape}
			src={src}
			alt=""
			loading="lazy"
			decoding="async"
			onLoad={(e) => logo && setShape(e.currentTarget.naturalHeight < e.currentTarget.naturalWidth * 1.2 ? "logo" : "")}
			onError={onError}
		/>
	);
}

function Thumb({ src, logo }: { src: string; logo?: boolean }) {
	const [broken, setBroken] = useState("");
	return (
		<span class="ge-thumb" aria-hidden="true">
			{broken === src ? <Icon name="gamepad" size={14} /> : <CoverImg key={src} src={src} logo={logo} onError={() => setBroken(src)} />}
		</span>
	);
}

type Auto = { text?: string; genres?: string[] };

function GameForm({
	base,
	game,
	saved,
	mine,
	online,
	tags,
	patch,
	reset,
}: {
	base: string;
	game: Game;
	saved: Override;
	mine: Override;
	online: boolean;
	tags: string[];
	patch: (next: Override) => void;
	reset: () => void;
}) {
	const [auto, setAuto] = useState<Auto>({});
	// the Steam game just picked is shown at once: the server knows it from the search. Another match is known once saved.
	const moved = (mine.match ?? "") !== (saved.match ?? "");
	const from = !moved ? game.id : /^\d/.test(mine.match ?? "") ? mine.match! : "";
	useEffect(() => {
		setAuto({});
		if (!from) return;
		const stop = new AbortController();
		api<Auto>("GET", `${base}/details?${new URLSearchParams({ id: from, lang: lang.value, raw: "1" })}`, undefined, stop.signal)
			.then((p) => stop.signal.aborted || setAuto(p ?? {}))
			.catch(() => {});
		return () => stop.abort();
	}, [from]);
	const steam = game.source === "steam";
	const options = [...new Set([...(auto.genres ?? []), ...tags])].map((x) => ({ value: x, label: x }));
	return (
		<div class="gl-edit ge-edit">
			<header class="gl-head">
				<input
					class="gl-name"
					aria-label={t("games.game_name")}
					placeholder={game.name}
					value={mine.name ?? ""}
					maxLength={120}
					onInput={(e) => patch({ name: e.currentTarget.value })}
				/>
				<Reset on={!!mine.name} clear={() => patch({ name: "" })} />
				{Object.keys(mine).length > 0 && (
					<button type="button" class="btn ghost" onClick={reset}>
						<Icon name="undo" size={16} />
						{t("games.reset_game")}
					</button>
				)}
			</header>
			<p class="hint ge-source">
				{t(`games.source_${game.source}`)}
				{mine.name && ` · ${t("games.named_by_launcher", { name: game.name })}`}
			</p>

			<section class="gl-section">
				<h3>{t("games.pictures")}</h3>
				<div class="ge-art">
					{KINDS.map((kind) => (
						<ArtSlot
							key={`${kind}${from}`}
							base={base}
							game={game}
							from={from}
							kind={kind}
							name={mine[kind]}
							saved={saved[kind] === mine[kind]}
							set={(v) => patch({ [kind]: v })}
						/>
					))}
				</div>
				<p class="hint">{t("games.pictures_hint")}</p>
			</section>

			{!steam && (
				<section class="gl-section">
					<h3>{t("games.steam_match")}</h3>
					<MatchSelect base={base} mine={mine} online={online} patch={patch} />
					<p class="hint">
						{moved && !from
							? t("games.match_after_save")
							: online
								? t("games.steam_match_hint")
								: t("games.steam_match_offline", { setting: t("games.covers_online") })}
					</p>
				</section>
			)}

			<section class="gl-section">
				<div class="ge-row-head">
					<h3 id={`ge-text-${game.id}`}>{t("games.about_game")}</h3>
					<Reset on={!!mine.text} clear={() => patch({ text: "" })} />
				</div>
				<textarea
					aria-labelledby={`ge-text-${game.id}`}
					rows={5}
					maxLength={2000}
					placeholder={auto.text || t("games.about_game_placeholder")}
					value={mine.text ?? ""}
					onInput={(e) => patch({ text: e.currentTarget.value })}
				/>
			</section>

			<section class="gl-section">
				<div class="ge-row-head">
					<h3>{t("games.tags")}</h3>
					<Reset on={!!mine.tags?.length} clear={() => patch({ tags: [] })} />
				</div>
				<ListField value={mine.tags ?? []} options={options} set={(v) => patch({ tags: v.slice(0, 12) })} />
				{!mine.tags?.length && auto.genres?.length ? <p class="hint">{t("games.tags_from_store", { tags: auto.genres.join(", ") })}</p> : null}
			</section>

			<section class="gl-section">
				<h3 id={`ge-stars-${game.id}`}>{t("games.your_rating_label")}</h3>
				<Stars value={mine.stars ?? 0} label={`ge-stars-${game.id}`} set={(stars) => patch({ stars })} />
			</section>

			<section class="gl-section">
				<h3 id={`ge-note-${game.id}`}>{t("games.your_note")}</h3>
				<textarea
					aria-labelledby={`ge-note-${game.id}`}
					rows={3}
					maxLength={1000}
					placeholder={t("games.note_placeholder")}
					value={mine.note ?? ""}
					onInput={(e) => patch({ note: e.currentTarget.value })}
				/>
			</section>
		</div>
	);
}

function Reset({ on, clear }: { on: boolean; clear: () => void }) {
	if (!on) return null;
	return (
		<button type="button" class="mini" title={t("games.use_automatic")} aria-label={t("games.use_automatic")} onClick={clear}>
			<Icon name="undo" size={16} />
		</button>
	);
}

// A picture just uploaded is one of DashHub's photos until the games are saved, a saved one is served by the library.
function ArtSlot({ base, game, from, kind, name, saved, set }: { base: string; game: Game; from: string; kind: Kind; name?: string; saved: boolean; set: (v: string) => void }) {
	const { busy, add, picker, pick, dropped } = usePhotoUpload(false, ([n]) => set(n));
	const v: Record<string, string> = game.art ? { v: game.art } : {};
	const tries = name ? [photoUrl(name), saved ? art(base, game.id, kind, v) : undefined] : [from ? art(base, from, kind, { auto: "1", ...v }) : undefined];
	const [failed, setFailed] = useState<string[]>([]);
	const src = tries.find((x): x is string => !!x && !failed.includes(x));
	const label = t(`games.art_${kind}`);
	return (
		<div class={`ge-slot ${kind}`}>
			<button
				type="button"
				class={`ge-pic${src ? "" : " none"}`}
				disabled={!!busy}
				aria-busy={!!busy}
				aria-label={t("games.choose_picture", { name: label })}
				title={t("games.choose_picture", { name: label })}
				onClick={pick}
				onDragOver={(e) => e.preventDefault()}
				onDrop={(e) => {
					e.preventDefault();
					void add(dropped(e).slice(0, 1));
				}}>
				{src ? (
					<CoverImg key={src} src={src} logo={kind === "cover" && !name && game.fit === "logo"} onError={() => setFailed((f) => [...f, src])} />
				) : (
					<Icon name="image" size={22} />
				)}
				<span class="gl-cover-hint">
					<Icon name={busy ? "upload" : "image"} size={16} />
				</span>
			</button>
			<span class="ge-slot-foot">
				<span class="ge-slot-name">
					{label}
					<small>{name ? t("games.yours") : t("games.automatic")}</small>
				</span>
				{name && (
					<button type="button" class="mini" title={t("games.use_automatic")} aria-label={`${t("games.use_automatic")}: ${label}`} onClick={() => set("")}>
						<Icon name="undo" size={14} />
					</button>
				)}
			</span>
			{picker}
		</div>
	);
}

// a Steam app id or store link
const steamId = (v: string) => /^(?:https?:\/\/store\.steampowered\.com\/app\/)?([1-9]\d{0,9})(?:\/\S*)?$/.exec(v.trim())?.[1];

function MatchSelect({ base, mine, online, patch }: { base: string; mine: Override; online: boolean; patch: (next: Override) => void }) {
	const [found, setFound] = useState<Option[]>([]);
	const [loading, setLoading] = useState(false);
	const [typed, setTyped] = useState("");
	useEffect(() => {
		const q = typed.trim();
		if (!online || q.length < 2) return setFound([]);
		const stop = new AbortController();
		setLoading(true);
		const timer = setTimeout(() => {
			api<Option[]>("GET", `${base}/steam_search?${new URLSearchParams({ q, lang: lang.value })}`, undefined, stop.signal)
				.then((list) => stop.signal.aborted || setFound(list.map((o) => ({ ...o, icon: "steam" }))))
				.catch((e) => stop.signal.aborted || say(e.message))
				.finally(() => stop.signal.aborted || setLoading(false));
		}, 300);
		return () => {
			clearTimeout(timer);
			stop.abort();
		};
	}, [typed, online]);
	const fixed: Option[] = [
		{ value: "", label: t("games.match_automatic"), icon: "search" },
		{ value: "none", label: t("games.not_on_steam"), icon: "x" },
	];
	const pick = (v: string) => {
		const hit = found.find((o) => o.value === v);
		if (hit) return patch({ match: hit.value, match_name: hit.label });
		patch({ match: steamId(v) ?? v, match_name: "" });
	};
	const value = mine.match ?? "";
	return (
		<Select
			value={value}
			options={typed.trim() ? found : fixed}
			onChange={pick}
			search
			custom={online && !loading && !found.length && !!steamId(typed)}
			loading={loading}
			onQuery={setTyped}
			note={
				online
					? typed.trim().length < 2
						? t("editor.type_to_search", { n: 2 })
						: t("editor.nothing_matches_query", { query: typed.trim() })
					: t("games.steam_match_offline", { setting: t("games.covers_online") })
			}
			selected={value && value !== "none" ? { value, label: mine.match_name || t("games.steam_app", { id: value }), icon: "steam" } : fixed.find((o) => o.value === value)}
			placeholder={fixed[0].label}
			label={t("games.steam_match")}
		/>
	);
}

function Stars({ value, label, set }: { value: number; label: string; set: (n: number) => void }) {
	return (
		<div class="ge-stars" role="group" aria-labelledby={label}>
			{[1, 2, 3, 4, 5].map((n) => (
				<button
					type="button"
					key={n}
					aria-pressed={value === n}
					class={`ge-star${n <= value ? " on" : ""}`}
					aria-label={t("games.n_of_5", { n })}
					title={t("games.n_of_5", { n })}
					onClick={() => set(value === n ? 0 : n)}>
					<Icon name={n <= value ? "star-fill" : "star"} size={22} />
				</button>
			))}
			{value > 0 && (
				<button type="button" class="btn ghost ge-unrate" onClick={() => set(0)}>
					{t("games.no_rating")}
				</button>
			)}
		</div>
	);
}
