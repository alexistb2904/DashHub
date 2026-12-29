import { useEffect, useState } from "preact/hooks";
import { locale, t } from "../../core/i18n";
import { Icon } from "../../core/icons";
import { api } from "../../core/store";
import { Switch } from "../controls/ui";

const RESTART = "hooks.restart_name_to_load_the_hooks";
const AGENTS = [
	{ id: "claude", name: "Claude Code", icon: "bot", approve: true, next: "hooks.start_a_new_claude_code_session" },
	{ id: "codex", name: "Codex", icon: "terminal", approve: true, next: "hooks.trust_the_hooks_in_codex_settings" },
	{ id: "copilot", name: "GitHub Copilot CLI", icon: "terminal", approve: true, next: RESTART },
	{ id: "gemini", name: "Gemini CLI", icon: "terminal", approve: false, next: RESTART },
	{ id: "cursor", name: "Cursor", icon: "bot", approve: false, next: RESTART },
	{ id: "muse", name: "Muse Code", icon: "terminal", approve: true, next: RESTART },
	{ id: "antigravity", name: "Antigravity", icon: "bot", approve: false, next: RESTART },
	{ id: "opencode", name: "OpenCode", icon: "terminal", approve: true, next: RESTART },
	{ id: "amp", name: "Amp", icon: "terminal", approve: false, next: RESTART },
	{ id: "hermes", name: "Hermes Agent", icon: "bot", approve: false, next: "hooks.turn_on_the_plugin_with_hermes" },
	{ id: "grok", name: "Grok", icon: "terminal", approve: false, next: RESTART },
	{ id: "qwen", name: "Qwen Code", icon: "terminal", approve: true, next: RESTART },
	{ id: "workbuddy", name: "WorkBuddy", icon: "terminal", approve: true, next: RESTART },
	{ id: "zcode", name: "ZCode", icon: "bot", approve: true, next: RESTART },
	{ id: "kiro", name: "Kiro", icon: "bot", approve: true, next: RESTART },
	{ id: "kimi", name: "Kimi Code", icon: "terminal", approve: false, next: RESTART },
	{ id: "vibe", name: "Mistral Vibe", icon: "terminal", approve: false, next: RESTART },
	{ id: "cline", name: "Cline", icon: "bot", approve: false, next: "hooks.turn_on_hooks_in_cline" },
	{ id: "commandcode", name: "Command Code", icon: "terminal", approve: false, next: RESTART },
	{ id: "droid", name: "Factory Droid", icon: "terminal", approve: false, next: RESTART },
	{ id: "auggie", name: "Auggie", icon: "terminal", approve: false, next: RESTART },
	{ id: "pi", name: "Pi", icon: "terminal", approve: false, next: "hooks.reload_pi" },
] as const;
type AgentInfo = (typeof AGENTS)[number];
type Agent = AgentInfo["id"];
type HookState = {
	state: "absent" | "installed" | "outdated" | "error";
	statusline: "none" | "dashhub" | "external";
	path: string;
	found?: boolean;
	error?: string;
};
type Hooks = Record<Agent, HookState>;

const STATUS = {
	absent: "hooks.hooks_not_installed",
	installed: "hooks.hooks_installed",
	outdated: "hooks.hook_update_available",
	error: "hooks.settings_cannot_be_read",
} as const;

const listOf = (agents: readonly AgentInfo[]) => new Intl.ListFormat(locale(), { type: "conjunction" }).format(agents.map((a) => a.name));
const nextOf = (a: AgentInfo) => t(a.next, { name: a.name });

export function AgentHooks({ onInstalled }: { onInstalled?: (installed: boolean) => void }) {
	const [hooks, setHooks] = useState<Hooks | null>(null);
	const [loading, setLoading] = useState(true);
	const [statusline, setStatusline] = useState(false);
	const [busy, setBusy] = useState<Agent | "all" | null>(null);
	const [loadError, setLoadError] = useState("");
	const [result, setResult] = useState<{ agent: Agent | "all"; error?: string; text?: string } | null>(null);

	const receive = (next: Hooks, resetStatusline = true) => {
		setHooks(next);
		if (resetStatusline) {
			setStatusline(next.claude.statusline === "dashhub" || (next.claude.statusline === "none" && next.claude.state === "absent"));
		}
		onInstalled?.(AGENTS.some(({ id }) => next[id].state === "installed"));
	};
	const refresh = async () => {
		setLoading(true);
		setLoadError("");
		try {
			receive(await api<Hooks>("GET", "/api/admin/agents/hooks"));
		} catch (e) {
			setLoadError((e as Error).message);
		} finally {
			setLoading(false);
		}
	};
	useEffect(() => {
		void refresh();
	}, []);

	async function change(agents: readonly AgentInfo[], remove = false) {
		const key = agents.length === 1 ? agents[0].id : "all";
		const claude = agents.some((a) => a.id === "claude");
		setBusy(key);
		setResult(null);
		try {
			const { hooks: next, errors } = await api<{ hooks: Hooks; errors: Partial<Record<Agent, string>> }>("POST", "/api/admin/agents/install", {
				agents: agents.map((a) => a.id),
				remove,
				statusline: claude ? statusline : undefined,
			});
			receive(next, claude && !errors.claude);
			const failed = agents.filter((a) => errors[a.id]);
			const error = key === "all" ? failed.map((a) => `${a.name}: ${errors[a.id]}`).join(" ") : errors[key];
			const done = agents.filter((a) => !errors[a.id]);
			const text = remove ? t("hooks.hooks_removed") : done.map(nextOf).join(" ");
			setResult({ agent: key, error: error || undefined, text });
		} catch (e) {
			setResult({ agent: key, error: (e as Error).message });
		} finally {
			setBusy(null);
		}
	}

	if (loading)
		return (
			<p class="hint" role="status">
				{t("hooks.checking_hooks")}
			</p>
		);
	if (loadError || !hooks)
		return (
			<div class="hook-cta">
				<p class="hint" role="alert">
					{t("hooks.could_not_read_hook_status")} {loadError}
				</p>
				<button type="button" class="btn" onClick={() => void refresh()}>
					{t("hooks.try_again")}
				</button>
			</div>
		);

	const found = AGENTS.filter((a) => hooks[a.id].found ?? true);
	const shown = found.length ? found : AGENTS;
	const others = found.length ? AGENTS.filter((a) => !found.includes(a)) : [];
	const todo = shown.filter((a) => hooks[a.id].state !== "installed");
	const installable = shown.filter((a) => hooks[a.id].state === "absent");
	const on = AGENTS.filter((a) => hooks[a.id].state === "installed");

	const message = (agent: Agent | "all") =>
		busy === agent ? (
			<p class="hint" role="status">
				{t("hooks.updating_hooks")}
			</p>
		) : (
			result?.agent === agent &&
			(result.error ? (
				<p class="hint warn" role="alert">
					{result.error}
				</p>
			) : (
				<p class="hint" role="status">
					{result.text}
				</p>
			))
		);

	const row = (a: AgentInfo) => {
		const info = hooks[a.id];
		const hasHooks = info.state === "installed" || info.state === "outdated";
		const claude = a.id === "claude";
		const changed = claude && statusline !== (info.statusline === "dashhub");
		return (
			<li class="hook-row" key={a.id}>
				<span class="hook-icon">
					<Icon name={a.icon} size={18} />
				</span>
				<div class="hook-main">
					<p class="hook-name">
						<strong>{a.name}</strong>
						<span class={`hook-state st-${info.state}`}>{t(STATUS[info.state])}</span>
					</p>
					{!a.approve && <p class="hint">{t("hooks.dashhub_only_tracks_sessions_for_this")}</p>}
					{info.error ? (
						<p class="hint warn" role="alert">
							{info.error}
						</p>
					) : (
						<>
							{hasHooks && <code class="agent-hook-path">{info.path}</code>}
							{info.state === "installed" && <p class="hint">{nextOf(a)}</p>}
							{claude && (
								<div class="agent-hook-option">
									<Switch checked={statusline} label={t("hooks.show_claude_usage_limits")} onChange={setStatusline} disabled={busy !== null} />
									<span>{t("hooks.show_claude_usage_limits")}</span>
								</div>
							)}
							{claude && statusline && info.statusline === "external" && <p class="hint">{t("hooks.dashhub_reads_the_usage_then_runs")}</p>}
						</>
					)}
					{todo.length > 0 && message(a.id)}
				</div>
				<div class="hook-acts">
					{info.error ? (
						<button type="button" class="btn" disabled={busy !== null} onClick={() => void refresh()}>
							{t("hooks.try_again")}
						</button>
					) : (
						<>
							{(info.state !== "installed" || changed) && (
								<button type="button" class="btn" disabled={busy !== null} onClick={() => void change([a])}>
									{hasHooks ? t("hooks.update_hooks") : t("hooks.install_hooks")}
								</button>
							)}
							{(hasHooks || info.statusline === "dashhub") && (
								<button type="button" class="btn ghost" disabled={busy !== null} onClick={() => void change([a], true)}>
									{t("hooks.remove_dashhub_hooks")}
								</button>
							)}
						</>
					)}
				</div>
			</li>
		);
	};

	const rest = others.length > 0 && (
		<details class="advanced">
			<summary>
				{t("hooks.other_agents", { n: others.length })}
				<Icon name="chevron-down" size={14} />
			</summary>
			<ul class="hook-rows">{others.map(row)}</ul>
		</details>
	);

	if (!todo.length)
		return (
			<div class="agent-hooks">
				<details class="hook-done">
					<summary>
						<Icon name="check" size={16} />
						<span class="hook-done-text">{t("hooks.hooks_on_for", { list: listOf(on) })}</span>
						<span class="hook-manage">
							{t("hooks.manage")}
							<Icon name="chevron-down" size={14} />
						</span>
					</summary>
					<ul class="hook-rows">{shown.map(row)}</ul>
					{rest}
				</details>
				{message(busy ?? result?.agent ?? "all")}
			</div>
		);

	return (
		<div class="agent-hooks">
			<div class="hook-cta">
				<span class="hook-cta-icon">
					<Icon name="plug" size={20} />
				</span>
				<div class="hook-cta-text">
					<strong>{t("hooks.connect_your_agents")}</strong>
					<p>{t(found.length ? "hooks.connect_hint" : "hooks.none_found")}</p>
					{found.length > 0 && installable.length > 0 && <p>{t("hooks.not_installed_yet", { list: listOf(installable) })}</p>}
				</div>
				{found.length > 0 && installable.length > 0 && (
					<button type="button" class="btn primary" disabled={busy !== null} onClick={() => void change(installable)}>
						{t("hooks.install_all", { n: installable.length })}
					</button>
				)}
			</div>
			{message("all")}
			<ul class="hook-rows">{shown.map(row)}</ul>
			{rest}
		</div>
	);
}
