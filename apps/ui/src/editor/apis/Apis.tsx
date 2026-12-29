import { useEffect, useRef, useState } from "preact/hooks";
import { locale, t } from "../../core/i18n";
import { Icon } from "../../core/icons";
import { getSettings, saveSettings } from "../../core/server";
import { api, deck, say, state, type ApiSource } from "../../core/store";
import { Empty } from "../automations/Automations";
import { ago } from "../fields/Fields";
import { addPreset, currentPage, mutate, uid } from "../model/model";
import { Select, Setting, Switch } from "../controls/ui";

type Answer = {
	ok: boolean;
	status?: number;
	ms?: number;
	size?: number;
	error?: string | null;
	value?: unknown;
	data?: unknown;
	raw?: string;
	headers?: Record<string, string>;
};
type Kept = { value?: unknown; error?: string | null };
type Key = string | number;

const METHODS = ["GET", "POST", "PUT", "PATCH", "DELETE"];
const SHOWN = 100;
const answers = new Map<string, Answer>();

const list = (): ApiSource[] => deck.value?.apis ?? [];
const save = (next: ApiSource[]) => mutate((d) => (d.apis = next));
const slug = (text: string) => text.replace(/\W/g, "_");
const pretty = (value: unknown, max = 8000) => {
	const text = typeof value === "string" ? value : (JSON.stringify(value, null, 2) ?? "null");
	return text.length > max ? `${text.slice(0, max)}\n…` : text;
};
const bytes = (n = 0) => (n < 1024 ? `${n} B` : n < 1048576 ? `${(n / 1024).toFixed(1)} KB` : `${(n / 1048576).toFixed(1)} MB`);
const pathOf = (keys: Key[]) => keys.join(".");
const jsOf = (keys: Key[]) => "data" + keys.map((k) => (typeof k === "number" ? `[${k}]` : /^[A-Za-z_$][\w$]*$/.test(k) ? `.${k}` : `[${JSON.stringify(k)}]`)).join("");

function describe(value: unknown) {
	if (Array.isArray(value)) return t("automate.api_kind_list", { n: value.length });
	if (value === null || value === undefined) return t("automate.api_kind_empty");
	if (typeof value === "object") return t("automate.api_kind_object", { n: Object.keys(value).length });
	if (typeof value === "number") return t("automate.api_kind_number");
	return t("automate.api_kind_text");
}

function usedBy(name: string) {
	const reads = new RegExp(`api\\.${name}\\b|"source":${JSON.stringify(name)}`);
	return (deck.value?.pages ?? []).map((p) => ({ page: p.name, n: p.widgets.filter((w) => reads.test(JSON.stringify(w))).length })).filter((x) => x.n);
}

const EXAMPLES: { name: string; label: string; source: Partial<ApiSource> }[] = [
	{
		name: "github_releases",
		label: "automate.api_example_releases",
		source: {
			url: "https://api.github.com/repos/OWNER/REPO/releases?per_page=100",
			every: 900,
			mode: "js",
			script: "return data.reverse().map((release) => ({\n  version: release.tag_name,\n  downloads: release.assets\n    .filter((a) => !/\\.(sig|json)$/.test(a.name))\n    .reduce((sum, a) => sum + a.download_count, 0),\n}));",
		},
	},
	{
		name: "github_repo",
		label: "automate.api_example_repo",
		source: { url: "https://api.github.com/repos/OWNER/REPO", every: 900, map: "stars = stargazers_count\nforks = forks_count\nissues = open_issues_count" },
	},
	{
		name: "rybbit",
		label: "automate.api_example_rybbit",
		source: {
			url: "https://app.rybbit.io/api/sites/SITE_ID/overview?start_date={today-29}&end_date={today}&time_zone=UTC",
			headers: '{"Authorization": "Bearer YOUR_API_KEY"}',
			path: "data",
			every: 300,
		},
	},
];

function Health({ name }: { name: string }) {
	const s = state.value.api_status?.[name];
	if (!s)
		return (
			<span class="api-row-state">
				<span class="dot" />
				{t("automate.api_not_run_yet")}
			</span>
		);
	return (
		<span class={`api-row-state${s.ok ? "" : " bad"}`} title={s.ok ? undefined : s.error}>
			<span class={`dot ${s.ok ? "on" : "bad"}`} />
			{s.ok ? t("automate.api_ok_ago", { when: ago(s.at) }) : s.error}
		</span>
	);
}

type Row = { key: string; value: string };
const SECRET = /auth|key|token|secret|pass|cookie/i;

function rowsOf(text?: string): Row[] | null {
	if (!text?.trim()) return [];
	try {
		const obj = JSON.parse(text);
		return obj && typeof obj === "object" && !Array.isArray(obj) ? Object.entries(obj).map(([key, value]) => ({ key, value: String(value) })) : null;
	} catch {
		return null;
	}
}

function Headers({ text, onChange }: { text?: string; onChange: (text: string) => void }) {
	const [rows, setRows] = useState<Row[] | null>(() => rowsOf(text));
	const [shown, setShown] = useState<number | null>(null);
	if (rows === null) {
		return (
			<div class="stack">
				<textarea class="api-code" rows={4} value={text} spellcheck={false} aria-label={t("automate.api_headers")} onInput={(e) => onChange(e.currentTarget.value)} />
				<p class="hint warn">{t("automate.api_headers_not_json")}</p>
			</div>
		);
	}
	const push = (next: Row[]) => {
		setRows(next);
		const kept = next.filter((r) => r.key.trim());
		onChange(kept.length ? JSON.stringify(Object.fromEntries(kept.map((r) => [r.key.trim(), r.value])), null, 1) : "");
	};
	const all = [...rows, { key: "", value: "" }];
	return (
		<div class="api-kv" role="table" aria-label={t("automate.api_headers")}>
			{all.map((r, i) => {
				const last = i === rows.length;
				const set = (patch: Partial<Row>) => push(last ? [...rows, { ...r, ...patch }] : rows.map((x, j) => (j === i ? { ...x, ...patch } : x)));
				const hide = SECRET.test(r.key) && shown !== i && !!r.value;
				return (
					<div class="api-kv-row" role="row" key={i}>
						<input
							value={r.key}
							spellcheck={false}
							placeholder={last ? t("automate.api_header_name") : ""}
							aria-label={t("automate.api_header_name")}
							onInput={(e) => set({ key: e.currentTarget.value })}
						/>
						<input
							class={hide ? "secret" : undefined}
							value={r.value}
							spellcheck={false}
							placeholder={last ? t("automate.api_header_value") : ""}
							aria-label={t("automate.api_header_value")}
							onFocus={() => setShown(i)}
							onBlur={() => setShown(null)}
							onInput={(e) => set({ value: e.currentTarget.value })}
						/>
						{last ? (
							<span />
						) : (
							<button type="button" class="btn mini" aria-label={t("editor.delete")} title={t("editor.delete")} onClick={() => push(rows.filter((_, j) => j !== i))}>
								<Icon name="x" size={14} />
							</button>
						)}
					</div>
				);
			})}
		</div>
	);
}

function Leaf({ value }: { value: unknown }) {
	if (typeof value === "string") return <span class="jv-str">"{value.length > 140 ? `${value.slice(0, 140)}…` : value}"</span>;
	if (typeof value === "number") return <span class="jv-num">{value}</span>;
	return <span class="jv-lit">{String(value)}</span>;
}

function Node({ name, value, keys, open, picked, onPick }: { name?: Key; value: unknown; keys: Key[]; open: boolean; picked: string; onPick: (keys: Key[]) => void }) {
	const here = pathOf(keys) === picked && keys.length > 0;
	const label =
		name === undefined ? null : (
			<button
				type="button"
				class={`jk${here ? " on" : ""}`}
				title={t("automate.api_keep_this")}
				onClick={(e) => {
					e.preventDefault();
					onPick(keys);
				}}>
				{typeof name === "number" ? name : name}
			</button>
		);
	if (value === null || typeof value !== "object") {
		return (
			<div class={`jrow${here ? " on" : ""}`}>
				{label}
				{label && <span class="jsep">:</span>}
				<Leaf value={value} />
			</div>
		);
	}
	const entries: [Key, unknown][] = Array.isArray(value) ? value.map((v, i) => [i, v]) : Object.entries(value);
	return (
		<details class="jnode" open={open}>
			<summary class={`jrow${here ? " on" : ""}`}>
				<Icon name="chevron-right" size={12} />
				{label}
				<span class="jcount">{Array.isArray(value) ? `[${entries.length}]` : `{${entries.length}}`}</span>
			</summary>
			<div class="jkids">
				{entries.slice(0, SHOWN).map(([k, v]) => (
					<Node key={k} name={k} value={v} keys={[...keys, k]} open={false} picked={picked} onPick={onPick} />
				))}
				{entries.length > SHOWN && <p class="jmore">{t("automate.api_n_more", { n: entries.length - SHOWN })}</p>}
			</div>
		</details>
	);
}

const keptOf = (a: Answer): Kept =>
	a.status && a.status >= 400 ? { error: t("automate.api_failed_status", { status: a.status }) } : a.error ? { error: a.error } : { value: a.value };

export function Apis({ pick, setPick }: { pick?: string; setPick: (id?: string) => void }) {
	const items = list();
	const selected = items.find((s) => s.id === pick) ?? items[0];
	const [answer, setAnswer] = useState<Answer | undefined>(selected && answers.get(selected.id));
	const [kept, setKept] = useState<Kept | undefined>();
	const [sending, setSending] = useState(false);
	const [view, setView] = useState<"body" | "headers">("body");
	const [confirm, setConfirm] = useState(false);
	const turn = useRef(0);
	const current = useRef(selected?.id);
	current.current = selected?.id;

	const replace = (s: ApiSource) => save(items.map((x) => (x.id === s.id ? s : x)));
	const patch = (p: Partial<ApiSource>) => selected && replace({ ...selected, ...p });
	const add = (name: string, source: Partial<ApiSource> = {}) => {
		let unique = name;
		for (let i = 2; items.some((x) => x.name === unique); i++) unique = `${name}_${i}`;
		const s: ApiSource = { id: uid(), name: unique, method: "GET", url: "", every: 300, enabled: true, ...source };
		save([...items, s]);
		setPick(s.id);
	};
	const send = async () => {
		if (!selected?.url) return;
		const id = selected.id;
		setSending(true);
		let got: Answer;
		try {
			got = await api<Answer>("POST", "/api/admin/feeds/test", selected);
		} catch (e) {
			got = { ok: false, error: (e as Error).message };
		}
		answers.set(id, got);
		if (id === current.current) {
			setAnswer(got);
			setKept(keptOf(got));
		}
		setSending(false);
	};

	useEffect(() => {
		const cached = selected && answers.get(selected.id);
		setAnswer(cached);
		setKept(cached && keptOf(cached));
		setConfirm(false);
		if (selected?.url && !cached && !selected.manual) send();
	}, [selected?.id]);

	const shaping = selected && JSON.stringify([selected.mode, selected.path, selected.map, selected.whole, selected.script]);
	useEffect(() => {
		if (!selected || answer?.data == null || (answer.status ?? 0) >= 400) return;
		const mine = ++turn.current;
		const timer = setTimeout(async () => {
			try {
				const out = await api<{ ok: boolean; value?: unknown; error?: string }>("POST", "/api/admin/feeds/shape", { data: answer.data, source: selected });
				if (mine === turn.current) setKept(out.ok ? { value: out.value } : { error: out.error });
			} catch (e) {
				if (mine === turn.current) setKept({ error: (e as Error).message });
			}
		}, 280);
		return () => clearTimeout(timer);
	}, [shaping, answer]);

	const starters = (
		<div class="api-examples">
			<p class="label">{t("automate.api_examples")}</p>
			{EXAMPLES.map((x) => (
				<button type="button" key={x.name} class="btn ghost" onClick={() => add(x.name, x.source)}>
					<Icon name="sparkle" size={14} />
					{t(x.label)}
				</button>
			))}
		</div>
	);
	if (!selected) {
		return (
			<Empty icon="api" title={t("automate.api_none_yet")} text={t("automate.api_explained")}>
				<button type="button" class="btn primary" onClick={() => add("my_api")}>
					<Icon name="plus" size={14} />
					{t("automate.api_create")}
				</button>
				{starters}
			</Empty>
		);
	}

	const method = METHODS.includes(selected.method ?? "") ? selected.method! : "GET";
	const js = selected.mode === "js";
	const variable = `api.${selected.name}`;
	const uses = usedBy(selected.name);
	const pickKeys = (keys: Key[]) => (js ? patch({ script: `return ${jsOf(keys)};` }) : patch({ path: pathOf(keys) }));
	const copy = async () => {
		await navigator.clipboard?.writeText(variable).catch(() => {});
		say(t("automate.api_copied", { name: variable }));
	};
	const failed = answer && (!answer.ok || (answer.status ?? 0) >= 400);

	return (
		<div class="studio-split apis">
			<div class="studio-list">
				<ul role="list">
					{items.map((s) => (
						<li key={s.id}>
							<button
								type="button"
								aria-current={s.id === selected.id}
								class={`api-row${s.id === selected.id ? " on" : ""}${s.enabled === false ? " off" : ""}`}
								onClick={() => setPick(s.id)}>
								<span class="api-method">{METHODS.includes(s.method ?? "") ? s.method : "GET"}</span>
								<span class="api-row-text">
									<span class="api-row-name">{s.name}</span>
									<Health name={s.name} />
								</span>
							</button>
						</li>
					))}
				</ul>
				<button type="button" class="btn dashed" onClick={() => add("my_api")}>
					<Icon name="plus" size={14} />
					{t("automate.api_new")}
				</button>
				{starters}
			</div>

			<div class="api-work" key={selected.id}>
				<header class="api-head">
					<input
						class="auto-name"
						value={selected.name}
						aria-label={t("automate.api_name")}
						spellcheck={false}
						onInput={(e) => patch({ name: slug(e.currentTarget.value) })}
					/>
					<button type="button" class="api-var" onClick={copy} title={t("automate.api_copy_variable")}>
						<Icon name="variable" size={14} />
						<code>{variable}</code>
						<Icon name="copy" size={14} />
					</button>
					<button
						type="button"
						class="btn small"
						onClick={() => {
							addPreset({ type: "value", w: 2, h: 2, label: selected.name, icon: "api", text: `{${variable}}`, fit: true });
							say(t("automate.added_to_page", { page: currentPage()?.name ?? "" }));
						}}>
						<Icon name="grid" size={14} />
						{t("automate.show_in_widget")}
					</button>
					<Switch checked={selected.enabled !== false} label={t("automate.api_enabled")} onChange={(v) => patch({ enabled: v, review: undefined, todo: undefined })} />
					<button
						type="button"
						class={`btn${confirm ? " danger" : " ghost"}`}
						aria-label={t("editor.delete")}
						title={t("editor.delete")}
						onClick={() => {
							if (!confirm) return setConfirm(true);
							answers.delete(selected.id);
							save(items.filter((x) => x.id !== selected.id));
							setPick(undefined);
						}}>
						<Icon name="trash" size={14} />
						{confirm && t("editor.confirm")}
					</button>
				</header>

				{selected.review && (
					<p class="api-review">
						<Icon name="shield" size={16} />
						{t("automate.api_imported_check")}
					</p>
				)}
				{selected.todo?.length ? (
					<p class="api-review">
						<Icon name="shield" size={16} />
						{t("automate.api_fill_in", { fields: selected.todo.map((f) => t(`automate.api_todo_${f}`)).join(", ") })}
					</p>
				) : null}
				<form
					class="api-bar"
					onSubmit={(e) => {
						e.preventDefault();
						send();
					}}>
					<div class="api-bar-method">
						<Select value={method} label={t("automate.api_method")} options={METHODS.map((m) => ({ value: m, label: m }))} onChange={(m) => patch({ method: m })} />
					</div>
					<input
						class="api-url"
						value={selected.url ?? ""}
						spellcheck={false}
						placeholder="https://api.example.com/v1/stats?from={today-7}"
						aria-label={t("automate.api_url")}
						onInput={(e) => patch({ url: e.currentTarget.value })}
					/>
					<button type="submit" class="btn primary" disabled={sending || !selected.url}>
						<Icon name={sending ? "refresh" : "send"} size={14} />
						{t(sending ? "automate.api_sending" : "automate.api_send")}
					</button>
				</form>
				<p class="hint api-url-hint">{t("automate.api_url_help")}</p>

				<div class="api-panes">
					<section class="api-setup" aria-label={t("automate.api_request")}>
						<div class="api-block">
							<h3>{t("automate.api_headers")}</h3>
							<Headers key={selected.id} text={selected.headers} onChange={(h) => patch({ headers: h })} />
							<p class="hint">{t("automate.api_secret_hint")}</p>
						</div>
						{method !== "GET" && (
							<div class="api-block">
								<h3>{t("automate.api_body")}</h3>
								<textarea
									class="api-code"
									rows={5}
									value={selected.body ?? ""}
									spellcheck={false}
									aria-label={t("automate.api_body")}
									placeholder='{"query": "..."}'
									onInput={(e) => patch({ body: e.currentTarget.value })}
								/>
							</div>
						)}
						<div class="api-block">
							<h3>{t("automate.api_keep")}</h3>
							<div class="segmented small" role="radiogroup" aria-label={t("automate.api_keep")}>
								<button type="button" role="radio" aria-checked={!js} class={js ? "" : "on"} onClick={() => patch({ mode: "path" })}>
									<Icon name="branch" size={14} />
									{t("automate.api_mode_path")}
								</button>
								<button
									type="button"
									role="radio"
									aria-checked={js}
									class={js ? "on" : ""}
									onClick={() =>
										patch({ mode: "js", script: selected.script || (selected.path ? `return ${jsOf(selected.path.split("."))};` : "return data;") })
									}>
									<Icon name="terminal" size={14} />
									{t("automate.api_mode_js")}
								</button>
							</div>
							{js ? (
								<>
									<textarea
										class="api-code api-script"
										rows={8}
										value={selected.script ?? ""}
										spellcheck={false}
										aria-label={t("automate.api_mode_js")}
										placeholder={"return data.items.map((item) => ({\n  name: item.title,\n  value: item.count,\n}));"}
										onInput={(e) => patch({ script: e.currentTarget.value })}
										onKeyDown={(e) => {
											if (e.key !== "Tab") return;
											e.preventDefault();
											document.execCommand("insertText", false, "  ");
										}}
									/>
									<p class="hint">{t("automate.api_js_help")}</p>
								</>
							) : (
								<>
									<label class="field">
										<span class="label">{t("automate.api_path")}</span>
										<input
											class="api-mono"
											value={selected.path ?? ""}
											spellcheck={false}
											placeholder="data.items"
											onInput={(e) => patch({ path: e.currentTarget.value })}
										/>
										<span class="hint">{t("automate.api_path_help")}</span>
									</label>
									<details class="advanced" open={!!selected.map}>
										<summary>
											{t("automate.api_map")}
											<Icon name="chevron-down" size={14} />
										</summary>
										<div class="stack">
											<textarea
												class="api-code"
												rows={4}
												value={selected.map ?? ""}
												spellcheck={false}
												aria-label={t("automate.api_map")}
												placeholder="name = title&#10;total = items.*.count | sum"
												onInput={(e) => patch({ map: e.currentTarget.value })}
											/>
											<span class="hint">{t("automate.api_map_help")}</span>
											<label class="field inline">
												<span class="label">{t("automate.api_whole")}</span>
												<Switch checked={!!selected.whole} label={t("automate.api_whole")} onChange={(v) => patch({ whole: v })} />
											</label>
											<span class="hint">{t("automate.api_whole_help")}</span>
										</div>
									</details>
								</>
							)}
						</div>
						<div class="api-block">
							<h3>{t("automate.api_when")}</h3>
							<div class="segmented small" role="radiogroup" aria-label={t("automate.api_when")}>
								<button type="button" role="radio" aria-checked={!selected.manual} class={selected.manual ? "" : "on"} onClick={() => patch({ manual: false })}>
									<Icon name="refresh" size={14} />
									{t("automate.api_run_auto")}
								</button>
								<button type="button" role="radio" aria-checked={!!selected.manual} class={selected.manual ? "on" : ""} onClick={() => patch({ manual: true })}>
									<Icon name="send" size={14} />
									{t("automate.api_run_manual")}
								</button>
							</div>
							{selected.manual ? (
								<span class="hint">{t("automate.api_run_manual_help", { name: selected.name })}</span>
							) : (
								<>
									<label class="field inline">
										<span class="label">{t("automate.api_every")}</span>
										<input
											type="number"
											class="api-every"
											min={0}
											step={5}
											value={selected.every ?? 0}
											onInput={(e) => patch({ every: Number(e.currentTarget.value) || 0 })}
										/>
									</label>
									<span class="hint">{t("automate.api_every_hint")}</span>
									<label class="field inline">
										<span class="label">{t("automate.api_on_open")}</span>
										<Switch checked={!!selected.open} label={t("automate.api_on_open")} onChange={(v) => patch({ open: v })} />
									</label>
									<span class="hint">{t("automate.api_on_open_help")}</span>
								</>
							)}
						</div>
					</section>

					<section class="api-result" aria-label={t("automate.api_response")} aria-busy={sending}>
						<div class="api-status">
							{answer?.status ? (
								<>
									<span class={`api-code-tag${failed ? " bad" : ""}`}>{answer.status}</span>
									<span>{answer.ms} ms</span>
									<span>{bytes(answer.size)}</span>
								</>
							) : (
								<span>{sending ? t("automate.api_sending") : answer?.error ? t("automate.api_no_answer") : t("automate.api_press_send")}</span>
							)}
							<div class="segmented small" role="radiogroup" aria-label={t("automate.api_response")}>
								<button type="button" role="radio" aria-checked={view === "body"} class={view === "body" ? "on" : ""} onClick={() => setView("body")}>
									{t("automate.api_response")}
								</button>
								<button type="button" role="radio" aria-checked={view === "headers"} class={view === "headers" ? "on" : ""} onClick={() => setView("headers")}>
									{t("automate.api_response_headers")}
								</button>
							</div>
						</div>
						<div class="api-answer">
							{answer?.error && !answer.status && (
								<p class="api-error">
									<Icon name="alert" size={16} />
									{answer.error}
								</p>
							)}
							{view === "headers" && answer?.headers && (
								<dl class="api-headers">
									{Object.entries(answer.headers).map(([k, v]) => (
										<div key={k}>
											<dt>{k}</dt>
											<dd>{v}</dd>
										</div>
									))}
								</dl>
							)}
							{view === "body" &&
								answer?.status !== undefined &&
								(answer.data !== undefined && answer.data !== null && typeof answer.data === "object" ? (
									<>
										<p class="hint">{t(js ? "automate.api_tree_hint_js" : "automate.api_tree_hint")}</p>
										<div class="jtree">
											<Node value={answer.data} keys={[]} open picked={js ? "" : (selected.path ?? "")} onPick={pickKeys} />
										</div>
									</>
								) : (
									<pre class="api-raw">{pretty(answer.raw ?? "")}</pre>
								))}
							{!answer && !sending && (
								<div class="api-idle">
									<Icon name="send" size={22} />
									<p>{t(selected.url ? "automate.api_press_send" : "automate.api_enter_url")}</p>
								</div>
							)}
						</div>
						<div class="api-kept">
							<div class="api-kept-head">
								<h3>{t("automate.api_value_kept")}</h3>
								{kept && !kept.error && kept.value !== undefined && <span class="hint">{describe(kept.value)}</span>}
							</div>
							{kept?.error ? (
								<p class="api-error">
									<Icon name="alert" size={16} />
									{kept.error}
								</p>
							) : kept?.value !== undefined ? (
								<pre class="api-raw">{pretty(kept.value, 4000)}</pre>
							) : (
								<p class="hint">{t("automate.api_kept_after_send")}</p>
							)}
							<p class="api-uses">
								<Icon name="grid" size={14} />
								{uses.length
									? t("automate.api_used_by", { pages: uses.map((u) => `${u.page} (${u.n})`).join(", ") })
									: t("automate.api_not_shown", { name: variable })}
							</p>
						</div>
					</section>
				</div>
			</div>
		</div>
	);
}

// Mirrors LIMITS in apps/server/dashhub/builtin/feeds.py: default, lowest, highest, unit.
const LIMITS: [key: string, def: number, lo: number, hi: number, unit: string][] = [
	["answer_mb", 4, 1, 200, "mb"],
	["value_kb", 150, 10, 10000, "kb"],
	["timeout", 15, 1, 300, "s"],
	["script_seconds", 1, 0.1, 60, "s"],
	["script_mb", 64, 8, 2048, "mb"],
	["min_every", 5, 1, 3600, "s"],
	["open_gap", 10, 0, 3600, "s"],
];

export function ApiLimits() {
	const [saved, setSaved] = useState<Record<string, number> | null>(null);
	useEffect(() => {
		void getSettings()
			.then((v) => setSaved(v.settings.api_limits ?? {}))
			.catch((e) => say(String(e.message ?? e)));
	}, []);
	if (!saved) return null;
	async function save(next: Record<string, number>) {
		setSaved(next);
		try {
			setSaved((await saveSettings({ api_limits: next })).settings.api_limits ?? {});
		} catch (e) {
			say(String((e as Error).message ?? e));
		}
	}
	const set = (key: string, def: number, value: number | null) => {
		const { [key]: _, ...rest } = saved;
		void save(value === null || value === def ? rest : { ...rest, [key]: value });
	};
	return (
		<>
			{LIMITS.map(([key, def, lo, hi, u]) => {
				const unit = t(`editor.api_unit_${u}`);
				return (
					<Setting
						key={key}
						for={`limit-${key}`}
						label={t(`editor.api_limit_${key}`)}
						hint={t(`editor.api_limit_${key}_help`, { value: `${def.toLocaleString(locale())} ${unit}` })}>
						<div class="row">
							<input
								id={`limit-${key}`}
								type="number"
								class="api-every"
								min={lo}
								max={hi}
								step="any"
								value={saved[key] ?? def}
								onChange={(e) => set(key, def, e.currentTarget.value === "" ? null : Math.min(Math.max(Number(e.currentTarget.value), lo), hi))}
							/>
							<span class="api-unit">{unit}</span>
						</div>
					</Setting>
				);
			})}
			<div class="row end">
				<button type="button" class="btn" disabled={!Object.keys(saved).length} onClick={() => void save({})}>
					<Icon name="refresh" size={14} />
					{t("editor.api_limits_reset")}
				</button>
			</div>
		</>
	);
}
