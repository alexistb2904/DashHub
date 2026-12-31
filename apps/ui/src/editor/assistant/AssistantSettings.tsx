import { useEffect, useState } from "preact/hooks";
import { lang, locale, t } from "../../core/i18n";
import { Icon } from "../../core/icons";
import { say } from "../../core/store";
import {
	configure,
	installDictation,
	limits,
	loadLimits,
	loadModels,
	loadStatus,
	models,
	removeDictation,
	running,
	signIn,
	signOut,
	status,
	type Access,
	type DictationModel,
	type ProviderId,
} from "./assistantState";
import { whenText } from "../automations/Triggers";
import { Group, Select, Setting } from "../ui";

export const USAGE = "https://chatgpt.com/settings/usage";
const PROVIDERS: ProviderId[] = ["chatgpt", "openai", "openrouter", "ollama", "lmstudio", "custom"];
const KEYS: Partial<Record<ProviderId, string>> = { openai: "https://platform.openai.com/api-keys", openrouter: "https://openrouter.ai/settings/keys" };
const ACCESS: Access[] = ["manual", "auto"];

const oops = (e: Error) => say(e.message);

export function sizeText(bytes: number) {
	return new Intl.NumberFormat(locale(), { style: "unit", unit: "megabyte", unitDisplay: "short", maximumFractionDigits: 0 }).format(bytes / 1e6);
}

/** Follows the state while something goes on outside this page: a sign-in in the browser, a download. */
function useFollow(active: boolean) {
	useEffect(() => {
		if (!active) return;
		const id = setInterval(() => void loadStatus().catch(() => {}), 1000);
		return () => clearInterval(id);
	}, [active]);
}

/** The sign-in ends in a browser and may leave this page asleep: coming back to it reads the state again. */
export function useFresh() {
	useEffect(() => {
		const look = () => void (document.visibilityState === "visible" && loadStatus().catch(() => {}));
		addEventListener("focus", look);
		document.addEventListener("visibilitychange", look);
		return () => {
			removeEventListener("focus", look);
			document.removeEventListener("visibilitychange", look);
		};
	}, []);
}

const languageName = (code: string) => {
	const name = new Intl.DisplayNames([locale()], { type: "language" }).of(code) ?? code;
	return name.charAt(0).toLocaleUpperCase(locale()) + name.slice(1);
};
export const dictationName = (m: DictationModel) => (m.language ? `${m.name} (${languageName(m.language)})` : m.name);
export const suggestedDictation = (models: DictationModel[]) => models.find((m) => m.language === lang.value) ?? models[0];

export function DictationProgress() {
	const { dictation } = status.value!;
	useFollow(!!dictation.loading);
	const model = dictation.models.find((m) => m.id === dictation.loading);
	if (!model) return null;
	const percent = Math.floor((dictation.downloaded / model.size) * 100);
	const label = t("assistant.downloading", { name: dictationName(model), percent });
	return (
		<div class="assist-load">
			<span class="hint">{label}</span>
			<button type="button" class="btn small" onClick={() => removeDictation().catch(oops)}>
				{t("assistant.cancel")}
			</button>
			<progress max={100} value={percent} aria-label={label} />
		</div>
	);
}

/** How much of the plan's five hours and week is used. An answer changes both, so they are read again after each one. */
export function PlanLimits({ compact }: { compact?: boolean }) {
	const busy = running.value;
	useEffect(() => {
		if (!busy) void loadLimits().catch(() => {});
	}, [busy]);
	const shown = (["five_hour", "week"] as const).filter((id) => limits.value[id]);
	if (!shown.length) return compact ? null : <p class="hint">{t("assistant.limits_none")}</p>;
	return (
		<ul class={`assist-limits${compact ? " compact" : ""}`}>
			{shown.map((id) => {
				const { percent, resets_at } = limits.value[id]!;
				const label = t(`assistant.limit_${id}`);
				const resets = resets_at ? t("assistant.limit_resets", { when: whenText(new Date(resets_at * 1000)) }) : "";
				return (
					<li key={id} class={percent >= 90 ? "full" : percent >= 75 ? "near" : undefined} title={compact ? resets : undefined}>
						<span>{label}</span>
						<span class="assist-percent">{t("assistant.limit_used", { percent })}</span>
						<progress max={100} value={percent} aria-label={label} />
						{!compact && resets && <span class="hint">{resets}</span>}
					</li>
				);
			})}
		</ul>
	);
}

function ChatGPT() {
	const { chatgpt } = status.value!;
	const [link, setLink] = useState("");
	useFollow(!chatgpt.signed_in);
	if (!chatgpt.available) return <p class="hint">{t("assistant.chatgpt_server")}</p>;
	const begin = async (other: boolean) => {
		try {
			const { url } = await signIn(other);
			setLink(url);
			window.open(url, "_blank", "noopener");
			await loadStatus();
		} catch (e) {
			oops(e as Error);
		}
	};
	if (chatgpt.signed_in)
		return (
			<>
				<p class="assist-plan" role="status">
					<Icon name="check" size={16} />
					<span>
						{t("assistant.plan_on")}
						{chatgpt.email && <span class="hint">{chatgpt.email}</span>}
					</span>
				</p>
				<PlanLimits />
				<div class="row">
					<a class="btn" href={USAGE} target="_blank" rel="noreferrer">
						{t("assistant.manage_usage")}
					</a>
					<button type="button" class="btn" onClick={() => signOut().catch(oops)}>
						{t("assistant.sign_out")}
					</button>
				</div>
			</>
		);
	return (
		<>
			<button type="button" class="btn assist-chatgpt" onClick={() => void begin(false)}>
				<Icon name="openai" size={18} />
				Continue with ChatGPT
			</button>
			{chatgpt.waiting && (
				<p class="hint" role="status">
					{t("assistant.finish_in_browser")}{" "}
					{link && (
						<a href={link} target="_blank" rel="noreferrer">
							{t("assistant.open_again")}
						</a>
					)}
				</p>
			)}
			{chatgpt.known && !chatgpt.waiting && (
				<button type="button" class="btn ghost small" onClick={() => void begin(true)}>
					{t("assistant.other_account")}
				</button>
			)}
			{chatgpt.error && (
				<p class="hint warn" role="alert">
					{chatgpt.error}
				</p>
			)}
		</>
	);
}

/** A text the owner types then saves: an address, a key. */
function Typed({ id, value, placeholder, secret, save }: { id: string; value: string; placeholder?: string; secret?: boolean; save: (value: string) => Promise<unknown> }) {
	const [text, setText] = useState(value);
	const [busy, setBusy] = useState(false);
	const field = { id, placeholder, value: text, autocomplete: "off", spellcheck: false, onInput: (e: { currentTarget: HTMLInputElement }) => setText(e.currentTarget.value) };
	return (
		<form
			class="assist-typed"
			noValidate
			onSubmit={(e) => {
				e.preventDefault();
				setBusy(true);
				save(text)
					.then(() => secret && setText(""), oops)
					.finally(() => setBusy(false));
			}}>
			{secret ? <input type="password" {...field} /> : <input type="url" {...field} />}
			<button type="submit" class="btn" disabled={busy || text.trim() === value.trim()}>
				<Icon name="check" size={16} />
				{t("editor.save")}
			</button>
		</form>
	);
}

const EFFORTS = ["none", "minimal", "low", "medium", "high", "xhigh", "max"];
const effortName = (id: string) => (EFFORTS.includes(id) ? t(`assistant.effort_${id}`) : id);

/** Which model answers and how hard it thinks. Nothing is picked for the owner: the first of a list may be the one that empties a plan. */
export function ModelPick({ id }: { id?: string }) {
	const { provider, providers, connected } = status.value!;
	const { url, key, model, effort } = providers[provider!];
	const { list, loading, error } = models.value;
	useEffect(() => loadModels(), [provider, url, key, connected]);
	const known = list.find((m) => m.value === model);
	// A name typed by hand is in no list: the usual levels are offered for it.
	const efforts = known ? known.efforts : model ? ["low", "medium", "high"] : [];
	const usual = known?.effort ? t("assistant.effort_auto_is", { effort: effortName(known.effort) }) : t("assistant.effort_auto");
	const pick = (value: string) => {
		const next = list.find((m) => m.value === value);
		configure({ model: value, ...(next && !next.efforts.includes(effort) && { effort: "" }) }).catch(oops);
	};
	return (
		<>
			<Select
				id={id}
				label={id ? undefined : t("assistant.model")}
				value={model}
				options={list.map((m) => ({ value: m.value, label: m.label, sub: m.about || undefined }))}
				loading={loading}
				custom
				selected={model ? { value: model, label: model } : undefined}
				placeholder={t("assistant.model_pick")}
				onChange={pick}
			/>
			{efforts.length > 0 && (
				<Select
					label={t("assistant.effort")}
					title={t("assistant.effort_hint")}
					search={false}
					value={effort}
					options={["", ...efforts].map((value) => ({
						value,
						label: value ? effortName(value) : usual,
						full: !value && !id && known?.effort ? effortName(known.effort) : undefined,
					}))}
					onChange={(value) => configure({ effort: value }).catch(oops)}
				/>
			)}
			{error && (
				<div class="assist-error" role="alert">
					<p>{error}</p>
					<button type="button" class="btn small" onClick={() => loadModels(true)}>
						<Icon name="refresh" size={14} />
						{t("editor.retry")}
					</button>
				</div>
			)}
		</>
	);
}

function Dictation() {
	const { dictation } = status.value!;
	const [pick, setPick] = useState("");
	useFollow(!!dictation.loading);
	const find = (id: string | null) => dictation.models.find((m) => m.id === id);
	const suggested = suggestedDictation(dictation.models);
	const model = find(pick) ?? find(dictation.installed) ?? suggested;
	const chosen = model.id;
	const languages = dictation.models.filter((m) => m.language);
	// TinyASR has one model per language: the list shows it once, and the language is picked below.
	const tiny = model.language ? model : suggested;
	const options = [tiny, ...dictation.models.filter((m) => !m.language)].map((m) => ({
		value: m.id,
		label: m.name,
		hint: sizeText(m.size),
		sub: t(`assistant.dictation_${m.language ? "tinyasr" : m.id.replace("-", "_")}`),
	}));
	return (
		<Group id="assistant-dictation" icon="mic" title={t("assistant.dictation")} hint={t("assistant.dictation_hint")}>
			{!dictation.supported ? (
				<p class="hint">{t("assistant.dictation_unsupported")}</p>
			) : (
				<Setting
					id="assistant-dictation-model"
					for="assistant-dictation-pick"
					label={t("assistant.dictation_model")}
					hint={
						dictation.installed
							? t("assistant.dictation_installed", { name: dictationName(find(dictation.installed)!) })
							: t("assistant.dictation_none")
					}>
					<Select id="assistant-dictation-pick" value={chosen} options={options} onChange={setPick} />
					{model.language && (
						<Select
							label={t("assistant.dictation_language")}
							title={t("assistant.dictation_language")}
							value={chosen}
							options={languages
								.map((m) => ({ value: m.id, label: languageName(m.language!), hint: sizeText(m.size) }))
								.sort((a, b) => a.label.localeCompare(b.label, locale()))}
							onChange={setPick}
						/>
					)}
					{dictation.loading ? (
						<DictationProgress />
					) : (
						<div class="row">
							{chosen !== dictation.installed && (
								<button type="button" class="btn primary" onClick={() => installDictation(chosen).then(() => setPick(""), oops)}>
									<Icon name="download" size={16} />
									{t(dictation.installed ? "assistant.dictation_change" : "assistant.dictation_install", {
										size: sizeText(model.size),
									})}
								</button>
							)}
							{dictation.installed && (
								<button type="button" class="btn danger" onClick={() => removeDictation().catch(oops)}>
									<Icon name="trash" size={16} />
									{t("assistant.dictation_remove")}
								</button>
							)}
						</div>
					)}
					{dictation.error && !dictation.loading && (
						<p class="hint warn" role="alert">
							{dictation.error}
						</p>
					)}
				</Setting>
			)}
		</Group>
	);
}

export function AssistantSettings() {
	const [failed, setFailed] = useState("");
	const now = status.value;
	const load = () => {
		setFailed("");
		loadStatus().catch((e: Error) => setFailed(e.message));
	};
	useEffect(load, []);
	useFresh();
	if (!now)
		return failed ? (
			<div class="assist-error" role="alert">
				<p>{failed}</p>
				<button type="button" class="btn small" onClick={load}>
					{t("editor.retry")}
				</button>
			</div>
		) : (
			<p class="hint">{t("editor.loading")}</p>
		);
	const { provider } = now;
	const saved = provider && now.providers[provider];
	const local = provider === "ollama" || provider === "lmstudio" || provider === "custom";
	return (
		<>
			<Group id="assistant-ai" icon="sparkle" title={t("assistant.ai")}>
				<Setting
					id="assistant-provider"
					for="assistant-provider-pick"
					label={t("assistant.provider")}
					hint={t(provider ? `assistant.data_${provider}` : "assistant.provider_hint")}>
					<Select
						id="assistant-provider-pick"
						value={provider ?? ""}
						placeholder={t("assistant.provider_pick")}
						options={PROVIDERS.map((id) => ({ value: id, label: t(`assistant.provider_${id}`) }))}
						onChange={(id) => configure({ provider: id }).catch(oops)}
					/>
				</Setting>
				{provider === "chatgpt" && (
					<Setting id="assistant-account" label={t("assistant.account")} hint={now.chatgpt.signed_in ? undefined : t("assistant.account_hint")}>
						<ChatGPT />
					</Setting>
				)}
				{saved && local && (
					<Setting id="assistant-url" for="assistant-url-input" label={t("assistant.address")} hint={t("assistant.address_hint")}>
						<Typed
							key={`${provider}${saved.url}`}
							id="assistant-url-input"
							value={saved.url}
							placeholder="http://127.0.0.1:8080/v1"
							save={(url) => configure({ url })}
						/>
					</Setting>
				)}
				{saved && provider !== "chatgpt" && (!local || provider === "custom") && (
					<Setting
						id="assistant-key"
						for="assistant-key-input"
						label={t("assistant.key")}
						hint={
							KEYS[provider] ? (
								<>
									{t("assistant.key_hint")}{" "}
									<a href={KEYS[provider]} target="_blank" rel="noreferrer">
										{t("assistant.key_get")}
									</a>
								</>
							) : (
								t("assistant.key_optional")
							)
						}>
						<Typed
							key={provider}
							id="assistant-key-input"
							value=""
							secret
							placeholder={saved.key ? t("assistant.key_saved") : undefined}
							save={(key) => configure({ key })}
						/>
						{saved.key && (
							<button type="button" class="btn small" onClick={() => configure({ key: "" }).catch(oops)}>
								<Icon name="trash" size={14} />
								{t("assistant.key_remove")}
							</button>
						)}
					</Setting>
				)}
				{now.connected && (
					<Setting
						id="assistant-model"
						for="assistant-model-pick"
						label={t("assistant.model")}
						hint={`${t(local ? "assistant.model_hint_local" : "assistant.model_hint")} ${t("assistant.effort_hint")}`}>
						<ModelPick key={provider} id="assistant-model-pick" />
					</Setting>
				)}
			</Group>
			<Group id="assistant-access" icon="lock" title={t("assistant.access")}>
				<Setting id="assistant-may" for="assistant-access-pick" label={t("assistant.access_label")} hint={t("assistant.access_hint")}>
					<Select
						id="assistant-access-pick"
						value={now.access}
						options={ACCESS.map((id) => ({ value: id, label: t(`assistant.access_${id}`), sub: t(`assistant.access_${id}_sub`) }))}
						onChange={(access) => configure({ access }).catch(oops)}
					/>
				</Setting>
			</Group>
			<Dictation />
		</>
	);
}
