import { useEffect, useLayoutEffect, useRef, useState } from "preact/hooks";
import { locale, t } from "../../core/i18n";
import { Icon } from "../../core/icons";
import { deck, enabledPlugins, plugins, say } from "../../core/store";
import { Markdown } from "../../widgets/Markdown";
import { configure, entries, installDictation, loadStatus, open, restart, running, send, status, stop, tokens, type Access, type Entry, type Step } from "./assistantState";
import { dictationName, DictationProgress, ModelPick, PlanLimits, sizeText, suggestedDictation, USAGE, useFresh } from "./AssistantSettings";
import { currentPage, findWidget, selected, showPanel, undo } from "../model";
import { isSaved, Proposal, Saved, widgetName } from "./Proposal";
import { reopen, settingsJump } from "../settings/Settings";
import { HoverInfo, Modal, Select } from "../ui";
import { useDictation } from "./useDictation";

const STEPS: Record<string, string> = {
	get_deck: "deck",
	get_page: "deck",
	get_logic: "deck",
	get_state: "state",
	list_actions: "catalog",
	list_widget_types: "catalog",
	get_examples: "catalog",
	get_html_guide: "html",
	get_options: "options",
	list_extensions: "extensions",
	get_extension: "extensions",
	add_widgets: "widgets",
	update_widget: "widgets",
	remove_widget: "widgets",
	add_page: "pages",
	update_page: "pages",
	remove_page: "pages",
	save_sequence: "sequence",
	save_automation: "automation",
	save_profile: "profile",
	remove_saved: "remove",
	configure_extension: "extension",
	show_message: "message",
	undo: "undo",
};

const pluginName = (id?: string) => plugins.value.find((p) => p.id === id)?.name;

function detail({ name, args }: Step) {
	const page = deck.value?.pages.find((p) => p.id === args.page)?.name ?? args.page;
	const saved = [...(deck.value?.sequences ?? []), ...(deck.value?.automations ?? []), ...(deck.value?.profiles ?? [])].find((x: any) => x.id === args.id) as
		{ name?: string } | undefined;
	const found =
		name === "get_options"
			? (args.search ?? pluginName(String(args.of).split(".")[0]))
			: (args.name ?? page ?? pluginName(args.extension ?? args.id) ?? saved?.name ?? args.search ?? args.path);
	return typeof found === "string" ? found : "";
}

const openSettings = () => {
	settingsJump.value = { tab: "assistant", id: "" };
	reopen("settings");
};

function Line({ entry, last }: { entry: Entry; last: boolean }) {
	if (entry.kind === "me") return <p class="assist-me">{entry.text}</p>;
	if (entry.kind === "text") return <Markdown text={entry.text} />;
	if (entry.kind === "changed")
		return (
			<p class="assist-step">
				<Icon name="check" size={14} />
				<span>{t("assistant.changed")}</span>
				{last && deck.value === entry.deck && (
					<button type="button" class="btn small" onClick={undo}>
						<Icon name="undo" size={14} />
						{t("editor.undo")}
					</button>
				)}
			</p>
		);
	if (entry.kind === "error")
		return (
			<div class="assist-error" role="alert">
				<p>{entry.message}</p>
				{entry.action === "settings" && (
					<button type="button" class="btn small" onClick={openSettings}>
						{t("assistant.open_settings")}
					</button>
				)}
				{entry.action === "usage" && (
					<a class="btn small primary" href={USAGE} target="_blank" rel="noreferrer">
						{t("assistant.manage_usage")}
					</a>
				)}
			</div>
		);
	if (entry.state === "ask") return <Proposal step={entry} />;
	if (isSaved(entry)) return <Saved step={entry} />;
	const about = detail(entry);
	return (
		<p class={`assist-step ${entry.state}`} title={entry.message}>
			{entry.state === "run" ? <span class="dot live" /> : <Icon name={entry.state === "done" ? "check" : entry.state === "error" ? "alert" : "x"} size={14} />}
			<span>
				{t(`assistant.step_${STEPS[entry.name] ?? "run"}`)}
				{about && ` · ${about}`}
				{entry.state === "refused" && ` · ${t("assistant.refused")}`}
			</span>
		</p>
	);
}

const MODES: [Access, string][] = [
	["manual", "shield"],
	["auto", "lock-open"],
];

function Composer() {
	const [text, setText] = useState("");
	const [consent, setConsent] = useState(false);
	const box = useRef<HTMLTextAreaElement>(null);
	const { phase, start, finish } = useDictation((said) => {
		setText((now) => (now.trim() ? `${now.trim()} ${said}` : said));
		box.current?.focus();
	});
	const now = status.value!;
	const { dictation } = now;
	const picked = !!now.provider && !!now.providers[now.provider].model;
	const model = suggestedDictation(dictation.models);
	useEffect(() => box.current?.focus(), []);
	useLayoutEffect(() => {
		const el = box.current!;
		el.style.height = "0";
		el.style.height = `${Math.min(el.scrollHeight + 2, 160)}px`;
	}, [text]);
	const go = () => {
		if (running.value || !text.trim() || !picked) return;
		void send(text).then(() => loadStatus().catch(() => {}));
		setText("");
	};
	const suggestions = [
		t("assistant.try_widget"),
		t("assistant.try_page"),
		enabledPlugins.value.has("homeassistant") ? t("assistant.try_home") : t("assistant.try_media"),
		t("assistant.try_automation"),
	];
	return (
		<form
			class="assist-form"
			onSubmit={(e) => {
				e.preventDefault();
				go();
			}}>
			{!entries.value.length && (
				<div class="chips">
					{suggestions.map((s) => (
						<button
							type="button"
							key={s}
							class="chip"
							onClick={() => {
								setText(s);
								box.current?.focus();
							}}>
							{s}
						</button>
					))}
				</div>
			)}
			{dictation.loading && <DictationProgress />}
			{dictation.error && !dictation.installed && !dictation.loading && <p class="hint warn">{dictation.error}</p>}
			<div class="assist-box">
				<textarea
					ref={box}
					rows={1}
					value={text}
					maxLength={20000}
					aria-label={t("assistant.ask")}
					placeholder={phase === "listening" ? t("assistant.listening") : phase === "writing" ? t("assistant.writing") : t("assistant.ask")}
					onInput={(e) => setText(e.currentTarget.value)}
					onKeyDown={(e) => {
						if (e.key !== "Enter" || e.shiftKey || e.isComposing) return;
						e.preventDefault();
						go();
					}}
				/>
				{dictation.supported && !dictation.loading && (
					<button
						type="button"
						class={`mini${phase === "listening" ? " on" : ""}`}
						disabled={phase === "writing"}
						aria-pressed={phase === "listening"}
						aria-label={t(phase === "listening" ? "assistant.mic_stop" : "assistant.mic")}
						title={t(phase === "listening" ? "assistant.mic_stop" : "assistant.mic")}
						onClick={() => (phase === "listening" ? finish() : dictation.installed ? void start() : setConsent(true))}>
						<Icon name={phase === "listening" ? "mic-wave" : "mic"} size={18} />
					</button>
				)}
				{running.value ? (
					<button type="button" class="mini on" aria-label={t("assistant.stop")} title={t("assistant.stop")} onClick={stop}>
						<Icon name="stop" size={18} />
					</button>
				) : (
					<button
						type="submit"
						class="mini on"
						disabled={!text.trim() || !picked}
						aria-label={t("assistant.send")}
						title={t(picked ? "assistant.send" : "assistant.model_pick")}>
						<Icon name="send" size={18} />
					</button>
				)}
			</div>
			<div class="assist-about">
				{now.connected && <ModelPick key={now.provider} />}
				<Select
					label={t("assistant.access_label")}
					title={t("assistant.access_label")}
					value={now.access}
					options={MODES.map(([value, icon]) => ({ value, icon, label: t(`assistant.access_${value}`), sub: t(`assistant.access_${value}_sub`) }))}
					onChange={(access) => configure({ access }).catch((e: Error) => say(e.message))}
				/>
			</div>
			{!picked && <p class="hint">{t("assistant.model_first")}</p>}
			{now.provider === "chatgpt" && (
				<p class="hint">
					{t("assistant.using_plan")}{" "}
					<a href={USAGE} target="_blank" rel="noreferrer">
						{t("assistant.manage_usage")}
					</a>
				</p>
			)}
			{now.provider === "chatgpt" && now.chatgpt.signed_in && <PlanLimits compact />}
			{consent && (
				<Modal
					title={t("assistant.dictation_ask")}
					onClose={() => setConsent(false)}
					footer={
						<>
							<button type="button" class="btn" onClick={() => setConsent(false)}>
								{t("assistant.no")}
							</button>
							<button
								type="button"
								class="btn primary"
								onClick={() => {
									setConsent(false);
									installDictation(model.id).catch((e: Error) => say(e.message));
								}}>
								<Icon name="download" size={16} />
								{t("assistant.yes_download")}
							</button>
						</>
					}>
					<p>{t("assistant.dictation_ask_text", { name: dictationName(model), size: sizeText(model.size) })}</p>
					<p class="hint">{t("assistant.dictation_ask_hint")}</p>
				</Modal>
			)}
		</form>
	);
}

function TokenInfo() {
	const used = tokens.value;
	return (
		<HoverInfo label={t("assistant.tokens")}>
			<strong>{t("assistant.tokens")}</strong>
			{used ? (
				<>
					<dl class="assist-tokens">
						{(["input", "cached", "output"] as const).map((kind) => (
							<div key={kind}>
								<dt>{t(`assistant.tokens_${kind}`)}</dt>
								<dd>{used[kind].toLocaleString(locale())}</dd>
							</div>
						))}
					</dl>
					<p class="hint">{t("assistant.tokens_hint")}</p>
				</>
			) : (
				<p class="hint">{t("assistant.tokens_none")}</p>
			)}
		</HoverInfo>
	);
}

function Panel() {
	const log = useRef<HTMLDivElement>(null);
	const stuck = useRef(true);
	const [failed, setFailed] = useState(false);
	const now = status.value;
	const load = () => {
		setFailed(false);
		loadStatus().catch(() => setFailed(true));
	};
	useEffect(load, []);
	useFresh();
	const widget = deck.value && findWidget(deck.value, selected.value);
	const about = [currentPage()?.name, widget && widgetName(widget)].filter(Boolean).join(" · ");
	useLayoutEffect(() => {
		const card = log.current?.querySelector(".assist-card.asks");
		// A question is read from its title. Its buttons stay in sight.
		if (card) card.scrollIntoView({ block: "start" });
		else if (stuck.current) log.current?.scrollTo({ top: log.current.scrollHeight });
	}, [entries.value]);
	const close = () => {
		open.value = false;
		requestAnimationFrame(() => document.querySelector<HTMLElement>(".assist-open")?.focus());
	};
	return (
		<aside
			class="assist"
			aria-label={t("assistant.title")}
			onKeyDown={(e) => {
				// The editor's own keys (Delete, arrows, copy) act on the selected widget. Undo stays the editor's.
				if (!((e.ctrlKey || e.metaKey) && /^[zyk]$/i.test(e.key))) e.stopPropagation();
				if (e.key === "Escape" && !e.defaultPrevented && !(e.target as Element).closest("dialog") && !e.currentTarget.querySelector(":popover-open")) close();
			}}>
			<header>
				<Icon name="sparkle" size={18} />
				<h2>
					{t("assistant.title")}
					{about && <span class="hint">{about}</span>}
				</h2>
				{entries.value.length > 0 && <TokenInfo />}
				<button
					type="button"
					class="mini"
					disabled={running.value || !entries.value.length}
					aria-label={t("assistant.restart")}
					title={t("assistant.restart")}
					onClick={restart}>
					<Icon name="plus" size={16} />
				</button>
				<button type="button" class="mini" aria-label={t("assistant.open_settings")} title={t("assistant.open_settings")} onClick={openSettings}>
					<Icon name="settings" size={16} />
				</button>
				<button type="button" class="mini" aria-label={t("hub.close")} title={t("hub.close")} onClick={close}>
					<Icon name="x" size={16} />
				</button>
			</header>
			<div
				class="assist-log"
				ref={log}
				role="log"
				aria-busy={running.value}
				tabIndex={0}
				aria-label={t("assistant.conversation")}
				onScroll={(e) => {
					const el = e.currentTarget;
					stuck.current = el.scrollHeight - el.scrollTop - el.clientHeight < 40;
				}}>
				{failed ? (
					<div class="assist-start">
						<p>{t("hub.the_pc_didnt_answer")}</p>
						<button type="button" class="btn" onClick={load}>
							{t("editor.retry")}
						</button>
					</div>
				) : !now ? (
					<p class="hint">{t("editor.loading")}</p>
				) : !entries.value.length ? (
					<div class="assist-start">
						<p>{t(now.connected ? "assistant.intro" : "assistant.intro_setup")}</p>
						{!now.connected && (
							<button type="button" class="btn primary" onClick={openSettings}>
								{t("assistant.choose")}
							</button>
						)}
					</div>
				) : (
					entries.value.map((e, i) => <Line key={i} entry={e} last={i === entries.value.length - 1} />)
				)}
				{running.value && !entries.value.some((e) => e.kind === "step" && (e.state === "run" || e.state === "ask")) && (
					<p class="assist-step run">
						<span class="dot live" />
						<span>{t("assistant.thinking")}</span>
					</p>
				)}
			</div>
			{now && (now.connected || entries.value.length > 0) && <Composer />}
		</aside>
	);
}

export function Assistant() {
	const waits = entries.value.some((e) => e.kind === "step" && e.state === "ask");
	if (open.value) return <Panel />;
	const label = t(waits ? "assistant.waits" : running.value ? "assistant.thinking" : "assistant.title");
	return (
		<button
			type="button"
			class={`assist-open${waits ? " waits" : ""}`}
			aria-label={label}
			title={label}
			onClick={() => {
				if (matchMedia("(min-width: 1180px)").matches) showPanel("right", true);
				open.value = true;
			}}>
			{waits || running.value ? <span class="dot live" /> : <Icon name="sparkle" size={20} />}
		</button>
	);
}
