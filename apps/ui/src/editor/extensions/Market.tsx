import type { ComponentChildren } from "preact";
import { useEffect, useRef, useState } from "preact/hooks";
import { t } from "../../core/i18n";
import { Icon } from "../../core/icons";
import { restartAndOpen } from "../../core/server";
import { say } from "../../core/store";
import { rank } from "../search";
import { count, Downloads, Tags } from "../library/Shelf";
import { WidgetStore } from "../library/WidgetStore";
import { ThemeStore } from "../themes/Themes";
import { themesWanted } from "../themes/themeState";
import { Modal } from "../ui";

const SHELVES = { extensions: ["puzzle", "editor.extensions"], themes: ["palette", "settings.themes"], widgets: ["grid", "editor.widgets"] } as const;

type Dependency = { kind: "extension"; slug: string; title: string; url: string; available: boolean; installed?: boolean } | { kind: "app"; name: string; url: string };
type Release = { tag: string; version: string; dashhub: string; published_at: string; notes: string; download: string };
type Listing = {
	slug: string;
	title: string;
	summary: string;
	logo?: string | null;
	author?: string;
	tags?: string[];
	builtin: boolean;
	downloads: number;
	likes?: number;
	url: string;
	installed: boolean;
};
type Manual = { label: string; body: File | string };
type Info = {
	slug: string;
	title: string;
	summary: string;
	author: { name: string };
	url: string;
	repo: string;
	logo?: string | null;
	latest: Release | null;
	recommended: Release | null;
	compatible: boolean;
	needs_update?: boolean;
	releases: Release[];
	app_version: string;
	builtin: boolean;
	installed: boolean;
	installed_tag?: string | null;
	blocked?: { reason: string } | null;
	notice?: { level: "info" | "warning" | "danger"; text: string } | null;
	dependencies?: Dependency[];
};

const ERRORS: Record<string, string> = {
	bad_name: "editor.market_error_bad_name",
	builtin: "editor.market_error_builtin",
	bad_archive: "editor.market_error_bad_archive",
	not_an_extension: "editor.market_error_not_an_extension",
	wrong_id: "editor.market_error_wrong_id",
	too_big: "editor.market_error_too_big",
	bad_source: "editor.market_error_bad_source",
	bad_release: "editor.market_error_bad_release",
	blocked: "editor.market_error_blocked",
	install_failed: "editor.market_error_install_failed",
};

export function slugFrom(text: string) {
	const value = text.trim();
	const fromLink = value.match(/\/extensions\/([a-z][a-z0-9_]{1,39})(?:[/?#]|$)/);
	return fromLink ? fromLink[1] : value.toLowerCase();
}

export function Logo({ src, name, icon }: { src?: string | null; name: string; icon?: string }) {
	const [broken, setBroken] = useState(false);
	return (
		<span class="mk-logo" aria-hidden="true">
			{src?.startsWith("https://") && !broken ? (
				<img src={src} alt="" loading="lazy" referrerPolicy="no-referrer" onError={() => setBroken(true)} />
			) : icon ? (
				<Icon name={icon} size={22} />
			) : (
				<span>{name.trim()[0]?.toUpperCase()}</span>
			)}
		</span>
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

function SiteLink({ url }: { url: string }) {
	return (
		<a class="btn ghost small mk-site" href={url} target="_blank" rel="noopener noreferrer">
			<Icon name="external" size={15} />
			{t("editor.market_see_site")}
		</a>
	);
}

export function Market({ initial, onInstalled }: { initial?: string; onInstalled?: () => void }) {
	const [query, setQuery] = useState("");
	const [info, setInfo] = useState<Info | null>(null);
	const [state, setState] = useState<"idle" | "loading" | "installing" | "done">("idle");
	const [error, setError] = useState("");
	const [tag, setTag] = useState("");
	const [list, setList] = useState<Listing[] | null>(null);
	const [listFailed, setListFailed] = useState(false);
	const [opening, setOpening] = useState("");
	const [zipUrl, setZipUrl] = useState("");
	const [manual, setManual] = useState<Manual | null>(null);
	const [doneName, setDoneName] = useState("");
	const [needsRestart, setNeedsRestart] = useState(false);
	const [dragging, setDragging] = useState(false);
	const picker = useRef<HTMLInputElement>(null);
	const [shelf, setShelf] = useState<"extensions" | "themes" | "widgets">(() => {
		const wanted = themesWanted.peek() && !initial;
		themesWanted.value = false;
		return wanted ? "themes" : "extensions";
	});

	const load = () => {
		setListFailed(false);
		setList(null);
		fetch("/api/admin/market")
			.then((r) => (r.ok ? r.json() : Promise.reject()))
			.then((b) => (b.offline ? setListFailed(true) : setList(b.extensions)))
			.catch(() => setListFailed(true));
	};
	const look = async (text: string) => {
		const slug = slugFrom(text);
		if (!slug) return;
		setState("loading");
		setOpening(slug);
		setError("");
		setInfo(null);
		const res = await fetch(`/api/admin/market/${encodeURIComponent(slug)}`).catch(() => null);
		setState("idle");
		setOpening("");
		if (!res?.ok) return setError(t(res?.status === 404 ? "editor.market_not_found" : "editor.market_offline"));
		const found: Info = await res.json();
		setInfo({ ...found, logo: found.logo ?? list?.find((e) => e.slug === found.slug)?.logo });
		setTag((found.compatible ? found.latest : (found.recommended ?? found.latest))?.tag ?? "");
	};
	useEffect(() => {
		if (initial) look(initial);
		load();
	}, []);
	const close = () => {
		setInfo(null);
		setManual(null);
		setError("");
		setState("idle");
	};

	const send = async (url: string, init: RequestInit, errors: Record<string, string> = ERRORS) => {
		setState("installing");
		setError("");
		const res = await fetch(url, { method: "POST", ...init }).catch(() => null);
		const body = (await res?.json().catch(() => ({}))) ?? {};
		if (res?.ok) {
			setDoneName(body.name ?? "");
			setNeedsRestart(body.restart !== false);
			if (info) setList((items) => items?.map((e) => (e.slug === info.slug ? { ...e, installed: true } : e)) ?? null);
			onInstalled?.();
			return setState("done");
		}
		setState("idle");
		setError(t(errors[body.error] ?? "editor.market_error_download_failed"));
	};
	const install = () =>
		send("/api/admin/market/install", {
			headers: { "Content-Type": "application/json" },
			body: JSON.stringify({ slug: info!.slug, tag }),
		});
	const installManual = () =>
		send(
			"/api/admin/market/manual",
			manual!.body instanceof File
				? { headers: { "Content-Type": "application/zip" }, body: manual!.body }
				: { headers: { "Content-Type": "application/json" }, body: JSON.stringify({ url: manual!.body }) },
			{ ...ERRORS, bad_source: "editor.market_error_https" }
		);
	const pick = (file?: File | null) => {
		if (file) setManual({ label: file.name, body: file });
	};

	const needle = query.trim().toLowerCase();
	const community = (list ?? []).filter((e) => !e.builtin);
	const shown = !needle
		? community
		: needle.includes("/")
			? community.filter((e) => e.slug === slugFrom(query))
			: rank(needle, community.map((e) => ({ name: e.title, text: `${e.title} ${e.slug} ${e.summary} ${e.author ?? ""} ${e.tags ?? ""}`, e }))).map((x) => x.e);
	const busy = state === "loading" || state === "installing";

	const chosen = info?.releases.find((r) => r.tag === tag);
	const have = info?.installed_tag;
	const haveAt = info?.releases.findIndex((r) => r.tag === have) ?? -1;
	const chosenAt = info?.releases.findIndex((r) => r.tag === tag) ?? -1;
	const haveVersion = info?.releases[haveAt]?.version ?? have?.replace(/^v/, "");
	const already =
		!info?.installed && !have
			? ""
			: !have
				? "editor.market_installed_already"
				: have === tag
					? "editor.market_installed_same"
					: haveAt !== -1 && haveAt < chosenAt
						? "editor.market_installed_newer"
						: "editor.market_installed_older";
	const choices =
		info && !info.compatible && info.latest ? [info.recommended, info.latest].filter((r, i, all): r is Release => !!r && all.findIndex((x) => x?.tag === r.tag) === i) : [];
	const canInstall = !!info && !info.builtin && !!info.latest && !info.blocked;

	const restart = !onInstalled && needsRestart && (
		<button type="button" class="btn primary" onClick={() => restartAndOpen("/edit").catch((e) => say(e.message))}>
			{t("editor.market_restart")}
		</button>
	);
	const later = (
		<button type="button" class={restart ? "btn ghost" : "btn primary"} onClick={close}>
			{t(!restart ? "editor.close" : "editor.market_later")}
		</button>
	);
	const Heading = onInstalled ? "h1" : "h3";

	const shelfBar = !onInstalled && (
		<div class="segmented mk-shelf" role="tablist" aria-label={t("editor.market_get")}>
			{(["extensions", "themes", "widgets"] as const).map((id) => (
				<button type="button" key={id} role="tab" class={shelf === id ? "on" : ""} aria-selected={shelf === id} onClick={() => setShelf(id)}>
					<Icon name={SHELVES[id][0]} size={16} />
					<span>{t(SHELVES[id][1])}</span>
				</button>
			))}
		</div>
	);
	if (shelf === "widgets")
		return (
			<div class="ext-detail mk">
				<header class="ext-head">
					<span class="lib-key">
						<Icon name="grid" size={24} />
					</span>
					<div class="ext-title">
						<Heading>{t("editor.widget_store")}</Heading>
						<p>{t("editor.widget_store_hint")}</p>
					</div>
					{shelfBar}
				</header>
				<WidgetStore />
			</div>
		);
	if (shelf === "themes")
		return (
			<div class="ext-detail mk">
				<header class="ext-head">
					<span class="lib-key">
						<Icon name="palette" size={24} />
					</span>
					<div class="ext-title">
						<Heading>{t("settings.themes")}</Heading>
						<p>{t("settings.theme_store_trust")}</p>
					</div>
					{shelfBar}
				</header>
				<ThemeStore />
			</div>
		);

	return (
		<div class="ext-detail mk">
			<header class="ext-head">
				<span class="lib-key">
					<Icon name="store" size={24} />
				</span>
				<div class="ext-title">
					<Heading>{t("editor.market_get")}</Heading>
					<p>{t("editor.market_trust")}</p>
				</div>
				{shelfBar}
			</header>

			<form
				class="mk-search"
				role="search"
				onSubmit={(e) => {
					e.preventDefault();
					if (needle && !shown.length) look(query);
				}}>
				<Icon name="search" size={18} />
				<input
					type="search"
					value={query}
					spellcheck={false}
					autoComplete="off"
					aria-label={t("editor.market_find_label")}
					placeholder={t("editor.market_find_label")}
					onInput={(e) => setQuery(e.currentTarget.value)}
				/>
			</form>
			{error && !info && !manual && (
				<p class="hint warn" role="alert">
					{error}
				</p>
			)}

			<section class="mk-section" aria-busy={!list && !listFailed}>
				<div class="mk-section-head">
					<h4>{needle ? t("editor.market_results") : t("editor.market_popular")}</h4>
					{!!shown.length && <span class="count">{shown.length}</span>}
				</div>
				{listFailed ? (
					<Empty icon="wifi-off" title={t("editor.market_offline_title")} hint={t("editor.market_offline_hint")}>
						<button type="button" class="btn" onClick={load}>
							<Icon name="refresh" size={16} />
							{t("editor.market_retry")}
						</button>
					</Empty>
				) : !list ? (
					<ul class="mk-list" aria-hidden="true">
						{[0, 1, 2].map((i) => (
							<li key={i} class="mk-row mk-ghost">
								<span class="mk-logo" />
								<div class="mk-main">
									<span class="mk-bar" />
									<span class="mk-bar short" />
								</div>
							</li>
						))}
					</ul>
				) : !shown.length ? (
					needle ? (
						<Empty icon="search" title={t("editor.market_no_match_title", { q: query.trim() })} hint={t("editor.market_no_match_hint")}>
							<button type="button" class="btn" disabled={busy} onClick={() => look(query)}>
								{state === "loading" ? t("editor.market_loading") : t("editor.market_look_up", { q: slugFrom(query) })}
							</button>
						</Empty>
					) : (
						<Empty icon="puzzle" title={t("editor.market_empty_title")} hint={t("editor.market_empty_hint")} />
					)
				) : (
					<ul class="mk-list">
						{shown.map((e) => (
							<li key={e.slug} class="mk-row">
								<Logo src={e.logo} name={e.title} />
								<div class="mk-main">
									<p class="mk-name">
										<strong>{e.title}</strong>
										{e.author && <span class="mk-by">{t("editor.market_by", { name: e.author })}</span>}
									</p>
									{e.summary && <p class="mk-sum">{e.summary}</p>}
									<Tags list={e.tags} />
									<p class="mk-meta">
										<Downloads n={e.downloads} />
										{!!e.likes && (
											<span>
												<Icon name="heart" size={14} />
												{count(e.likes)}
											</span>
										)}
										{e.installed && (
											<span class="mk-have">
												<Icon name="check" size={14} />
												{t("editor.market_needs_installed")}
											</span>
										)}
									</p>
								</div>
								<div class="mk-acts">
									<SiteLink url={e.url} />
									<button type="button" class="btn small" disabled={busy} onClick={() => look(e.slug)} aria-label={`${t("editor.market_install")} ${e.title}`}>
										{opening === e.slug ? t("editor.market_loading") : t(e.installed ? "editor.market_reinstall" : "editor.market_install")}
									</button>
								</div>
							</li>
						))}
					</ul>
				)}
			</section>

			{!onInstalled && (
				<section class="mk-section mk-manual">
					<div class="mk-section-head">
						<h4>{t("editor.market_manual")}</h4>
					</div>
					<button
						type="button"
						class={`mk-drop${dragging ? " on" : ""}`}
						onClick={() => picker.current?.click()}
						onDragOver={(e) => {
							e.preventDefault();
							setDragging(true);
						}}
						onDragLeave={() => setDragging(false)}
						onDrop={(e) => {
							e.preventDefault();
							setDragging(false);
							pick(e.dataTransfer?.files[0]);
						}}>
						<Icon name="file-zip" size={22} />
						<span class="mk-drop-text">
							<strong>{t(dragging ? "editor.market_drop_release" : "editor.market_drop")}</strong>
							<span>{t("editor.market_manual_hint")}</span>
						</span>
					</button>
					<input
						ref={picker}
						type="file"
						accept=".zip,application/zip"
						hidden
						onChange={(e) => {
							const file = e.currentTarget.files?.[0];
							e.currentTarget.value = "";
							pick(file);
						}}
					/>
					<form
						class="mk-link"
						onSubmit={(e) => {
							e.preventDefault();
							if (zipUrl.trim()) setManual({ label: zipUrl.trim(), body: zipUrl.trim() });
						}}>
						<label class="field">
							<span class="label">{t("editor.market_manual_link")}</span>
							<input
								type="url"
								value={zipUrl}
								spellcheck={false}
								autoComplete="off"
								placeholder="https://example.com/extension.zip"
								onInput={(e) => setZipUrl(e.currentTarget.value)}
							/>
						</label>
						<button type="submit" class="btn" disabled={!zipUrl.trim()}>
							{t("editor.market_install")}
						</button>
					</form>
				</section>
			)}

			{manual && (
				<Modal
					title={t("editor.market_manual_confirm")}
					onClose={close}
					locked={state === "installing"}
					footer={
						state === "done" ? (
							<>
								{later}
								{restart}
							</>
						) : (
							<>
								<button type="button" class="btn ghost" onClick={close}>
									{t("editor.market_cancel")}
								</button>
								<button type="button" class="btn primary" disabled={state === "installing"} onClick={installManual}>
									{t(state === "installing" ? "editor.market_installing" : "editor.market_install")}
								</button>
							</>
						)
					}>
					<div class="mk-confirm">
						<div class="mk-confirm-head">
							<Logo name={manual.label} icon={manual.body instanceof File ? "file-zip" : "globe"} />
							<div class="mk-confirm-title">
								<strong>{manual.label}</strong>
								<span>
									{manual.body instanceof File
										? t("editor.market_size", { n: (manual.body.size / 1024).toLocaleString(undefined, { maximumFractionDigits: 0 }) })
										: t("editor.market_from_link")}
								</span>
							</div>
						</div>
						{state === "done" ? (
							<p class="mk-done" role="status">
								<Icon name="check" size={18} />
								{t(needsRestart ? "editor.market_done" : "editor.market_installed_now", { name: doneName })}
							</p>
						) : (
							<p class="mk-warn">
								<Icon name="alert" size={16} />
								{t("editor.market_manual_trust")}
							</p>
						)}
						{error && (
							<p class="hint warn" role="alert">
								{error}
							</p>
						)}
					</div>
				</Modal>
			)}

			{info && (
				<Modal
					title={t("editor.market_confirm", { name: info.title })}
					onClose={close}
					locked={state === "installing"}
					footer={
						state === "done" ? (
							<>
								{later}
								{restart}
							</>
						) : (
							<>
								<SiteLink url={info.url} />
								<span class="mk-foot-gap" />
								<button type="button" class="btn ghost" onClick={close}>
									{t(canInstall ? "editor.market_cancel" : "editor.close")}
								</button>
								{canInstall && (
									<button type="button" class="btn primary" disabled={!tag || state === "installing"} onClick={install}>
										{t(
											state === "installing"
												? "editor.market_installing"
												: already === "editor.market_installed_older"
													? "editor.market_update"
													: already === "editor.market_installed_same"
														? "editor.market_reinstall"
														: "editor.market_install"
										)}
									</button>
								)}
							</>
						)
					}>
					<div class="mk-confirm">
						<div class="mk-confirm-head">
							<Logo src={info.logo} name={info.title} />
							<div class="mk-confirm-title">
								<strong>{info.title}</strong>
								<span>{t("editor.market_by", { name: info.author.name })}</span>
							</div>
						</div>
						{info.summary && <p class="mk-confirm-sum">{info.summary}</p>}
						{info.notice && (
							<p class={info.notice.level === "info" ? "mk-note" : "mk-warn"} role="note">
								<Icon name="alert" size={16} />
								{t("editor.market_notice", { text: info.notice.text })}
							</p>
						)}

						{state === "done" ? (
							<p class="mk-done" role="status">
								<Icon name="check" size={18} />
								{t(needsRestart ? "editor.market_done" : "editor.market_installed_now", { name: info.title })}
							</p>
						) : info.builtin ? (
							<p class="mk-note">
								<Icon name="check" size={16} />
								{t("editor.market_builtin")}
							</p>
						) : !info.latest ? (
							<p class="mk-note">{t("editor.market_no_release")}</p>
						) : info.blocked ? (
							<p class="mk-warn" role="alert">
								<Icon name="alert" size={16} />
								{t("editor.market_blocked")}
								{info.blocked.reason ? ` ${info.blocked.reason}` : ""}
							</p>
						) : (
							<>
								{!info.compatible && (
									<p class="mk-warn">
										<Icon name="alert" size={16} />
										{info.needs_update
											? t(info.recommended ? "editor.market_needs_update" : "editor.market_needs_update_only", {
													version: info.latest.version,
													dashhub: info.latest.dashhub,
												})
											: info.recommended
												? t("editor.market_warning", { version: info.latest.version, dashhub: info.latest.dashhub, app: info.app_version })
												: t("editor.market_none_fits", { app: info.app_version })}
									</p>
								)}
								{choices.length > 1 && (
									<div class="segmented" role="radiogroup" aria-label={t("editor.market_which_version")}>
										{choices.map((r) => (
											<button
												type="button"
												key={r.tag}
												role="radio"
												aria-checked={tag === r.tag}
												class={tag === r.tag ? "on" : ""}
												onClick={() => setTag(r.tag)}>
												{t(r.tag === info.recommended?.tag ? "editor.market_pick_fits" : "editor.market_pick_latest", { version: r.version })}
											</button>
										))}
									</div>
								)}
								<dl class="mk-facts">
									{chosen && (
										<div>
											<dt>{t("editor.market_version")}</dt>
											<dd>{chosen.version}</dd>
										</div>
									)}
									{chosen && (
										<div>
											<dt>{t("editor.market_built_for")}</dt>
											<dd>DashHub {chosen.dashhub}</dd>
										</div>
									)}
									{info.app_version && (
										<div>
											<dt>{t("editor.market_yours")}</dt>
											<dd>DashHub {info.app_version}</dd>
										</div>
									)}
								</dl>
								{already && <p class="hint">{t(already, { version: haveVersion ?? "" })}</p>}
							</>
						)}

						{!!info.dependencies?.length && state !== "done" && (
							<div class="mk-needs">
								<h4>{t("editor.market_needs")}</h4>
								<ul>
									{info.dependencies.map((d) =>
										d.kind === "extension" ? (
											<li key={d.slug}>
												<span>{d.title}</span>
												{d.installed ? (
													<span class="mk-have">
														<Icon name="check" size={14} />
														{t("editor.market_needs_installed")}
													</span>
												) : d.available ? (
													<button type="button" class="btn small" onClick={() => look(d.slug)}>
														{t("editor.market_needs_get")}
													</button>
												) : (
													<span class="hint warn">{t("editor.market_needs_gone")}</span>
												)}
											</li>
										) : (
											<li key={d.url}>
												<span>{d.name}</span>
												<a class="btn ghost small mk-site" href={d.url} target="_blank" rel="noopener noreferrer">
													<Icon name="external" size={15} />
													{t("editor.market_needs_app")}
												</a>
											</li>
										)
									)}
								</ul>
							</div>
						)}
						{error && (
							<p class="hint warn" role="alert">
								{error}
							</p>
						)}
					</div>
				</Modal>
			)}
		</div>
	);
}
