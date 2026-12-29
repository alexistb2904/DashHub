import { useEffect, useState } from "preact/hooks";
import { locale, t } from "../../core/i18n";
import { Icon } from "../../core/icons";
import { getNetwork, getSettings } from "../../core/server";
import { api, plugins, say, state } from "../../core/store";
import { pageAddress } from "../screens/Access";
import { Empty } from "./Automations";
import { ago } from "../fields/time";
import { formatValue } from "../fields/variables";
import { LOOPBACK } from "../machines";
import { addPreset, currentPage, dialog } from "../model";
import { Select } from "../ui";

type Call = { at: number; method: string; path: string; from: string; status: number; error: string };
type Pushed = { value?: unknown; at?: number };

const KEY = /^[A-Za-z0-9_-]{1,64}$/;

async function copy(text: string) {
	await navigator.clipboard?.writeText(text).catch(() => {});
	say(t("automate.hook_copied"));
}

export function showPushed(key: string) {
	addPreset({ type: "push.value", w: 4, h: 2, key, style: "value", stale: true });
	say(t("automate.added_to_page", { page: currentPage()?.name ?? "" }));
}

function useCalls() {
	const [calls, setCalls] = useState<Call[]>([]);
	useEffect(() => {
		const load = () =>
			api<Call[]>("GET", "/api/admin/push/calls")
				.then(setCalls)
				.catch(() => {});
		void load();
		const id = setInterval(() => {
			if (!document.hidden) void load();
		}, 3000);
		return () => clearInterval(id);
	}, []);
	return calls;
}

export function Webhooks() {
	const push = plugins.value.find((p) => p.id === "push");
	const calls = useCalls();
	const values = (state.value.push ?? {}) as Record<string, Pushed>;
	const keys = Object.keys(values).sort();
	const [key, setKey] = useState(keys[0] ?? "temperature");
	const lan = push?.config?.lan === true;
	// In the PC's own window the page is on 127.0.0.1, which another machine can't call: give it the PC's network address.
	const [origin, setOrigin] = useState(location.origin);
	useEffect(() => {
		if (!lan || !LOOPBACK) return setOrigin(location.origin);
		void Promise.all([getSettings(), getNetwork()]).then(
			([view, net]) => setOrigin(pageAddress(view, net.detected).replace(/\/$/, "")),
			() => {}
		);
	}, [lan]);
	if (!push?.enabled) {
		return (
			<Empty icon="send" title={t("automate.hook_off")} text={t("automate.hook_intro")}>
				<button type="button" class="btn primary" onClick={() => (dialog.value = "plugins")}>
					<Icon name="power" size={14} />
					{t("automate.hook_turn_on")}
				</button>
			</Empty>
		);
	}
	const secret = String(push.config?.key ?? "");
	const url = `${origin}/api/push/${KEY.test(key) ? key : "temperature"}`;
	const auth = lan && secret ? ` -H "Authorization: Bearer ${secret}"` : "";
	const examples = [
		`curl -X POST "${url}"${auth} -d 21.5`,
		`curl -X POST "${url}"${auth} -H "Content-Type: application/json" -d '{"value":"passed","sub":"main"}'`,
		`curl -X POST "${origin}/api/notify"${auth} -H "Content-Type: application/json" -d '{"title":"Deploy","text":"Live"}'`,
	];
	const full = lan && secret ? `${url}?token=${secret}` : url;
	return (
		<div class="studio-page hooks-page">
			<header class="studio-page-head">
				<div>
					<h2>{t("automate.tab_webhooks")}</h2>
					<p>{t("automate.hook_intro")}</p>
				</div>
			</header>

			<section class="hooks-card">
				<h3>{t("automate.hook_address")}</h3>
				<div class="hooks-key">
					<span class="label">{t("automate.hook_value_name")}</span>
					<Select
						value={key}
						custom
						search
						options={keys.map((k) => ({ value: k, label: k, hint: formatValue(values[k]?.value) }))}
						label={t("automate.hook_value_name")}
						onChange={(k) => KEY.test(k) && setKey(k)}
					/>
				</div>
				<div class="hooks-url">
					<code dir="ltr">{full}</code>
					<button type="button" class="btn small" onClick={() => void copy(full)}>
						<Icon name="copy" size={14} />
						{t("automate.hook_copy")}
					</button>
				</div>
				<p class="hint">{t(lan ? "automate.hook_lan_on" : "automate.hook_lan_off")}</p>

				{!lan && (
					<button type="button" class="btn small ghost" onClick={() => (dialog.value = "plugins")}>
						<Icon name="settings" size={14} />
						{t("automate.hook_open_settings")}
					</button>
				)}
				<h4>{t("automate.hook_examples")}</h4>
				{examples.map((x) => (
					<div key={x} class="hooks-url">
						<code dir="ltr">{x}</code>
						<button type="button" class="mini" aria-label={t("automate.hook_copy")} title={t("automate.hook_copy")} onClick={() => void copy(x)}>
							<Icon name="copy" size={14} />
						</button>
					</div>
				))}
			</section>

			<section class="hooks-card">
				<h3>{t("automate.hook_values")}</h3>
				{!keys.length && <p class="hint">{t("automate.hook_no_value")}</p>}
				<ul class="hooks-list" role="list">
					{keys.map((k) => (
						<li key={k}>
							<code>{k}</code>
							<span class="hooks-now">{formatValue(values[k]?.value)}</span>
							{values[k]?.at ? <span class="hint">{ago(values[k].at!)}</span> : <span />}
							<button type="button" class="btn small" onClick={() => showPushed(k)}>
								<Icon name="grid" size={14} />
								{t("automate.show_in_widget")}
							</button>
						</li>
					))}
				</ul>
			</section>

			<section class="hooks-card">
				<h3>{t("automate.hook_calls")}</h3>
				{!calls.length && <p class="hint">{t("automate.hook_no_call")}</p>}
				<ol class="runs" role="list">
					{calls.map((c, i) => (
						<li key={`${c.at}-${i}`} class={`run${c.status >= 400 ? " bad" : ""}`}>
							<span class={`dot ${c.status >= 400 ? "bad" : "on"}`} />
							<code class="run-name" dir="ltr">
								{c.method} {c.path}
							</code>
							<span class="run-meta">
								{c.status} · {c.from}
							</span>
							<time class="run-time" dateTime={new Date(c.at * 1000).toISOString()} title={new Date(c.at * 1000).toLocaleString(locale())}>
								{ago(c.at)}
							</time>
							{c.error && <p class="run-error">{c.error}</p>}
						</li>
					))}
				</ol>
			</section>
		</div>
	);
}
