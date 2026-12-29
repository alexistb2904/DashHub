import { useEffect, useState } from "preact/hooks";
import { t } from "../../core/i18n";
import { Icon } from "../../core/icons";
import { api } from "../../core/store";

type HookState = { state: "absent" | "installed" | "outdated" | "error"; error?: string };
type Distro = { distro: string; home: string; agents: Partial<Record<"claude" | "codex", HookState>> };
type Pc = { id: string; name: string; added: number };
type Added = { id: string; name: string; settings: unknown; pcs: Pc[] };

const STATUS = {
	absent: "hooks.hooks_not_installed",
	installed: "hooks.hooks_installed",
	outdated: "hooks.hook_update_available",
	error: "hooks.settings_cannot_be_read",
} as const;

const overall = (d: Distro): HookState["state"] => {
	const states = Object.values(d.agents).map((a) => a!.state);
	if (states.includes("error")) return "error";
	if (states.length && states.every((s) => s === "installed")) return "installed";
	return states.some((s) => s !== "absent") ? "outdated" : "absent";
};

function WslAgents() {
	const [distros, setDistros] = useState<Distro[]>([]);
	const [busy, setBusy] = useState("");
	const [note, setNote] = useState<{ distro: string; text: string; warn?: boolean } | null>(null);
	useEffect(() => {
		api<{ distros: Distro[] }>("GET", "/api/admin/agents/wsl").then(
			(r) => setDistros(r.distros),
			() => setDistros([]),
		);
	}, []);
	if (!distros.length) return null;
	const change = async (distro: string, remove: boolean) => {
		setBusy(distro);
		setNote(null);
		try {
			const r = await api<{ errors: Record<string, string>; distros: Distro[] }>("POST", "/api/admin/agents/wsl", { distro, remove });
			setDistros(r.distros);
			const errors = Object.values(r.errors);
			setNote({ distro, text: errors.length ? errors.join(" ") : t(remove ? "hooks.hooks_removed" : "hooks.wsl_done"), warn: errors.length > 0 });
		} catch (e) {
			setNote({ distro, text: (e as Error).message, warn: true });
		} finally {
			setBusy("");
		}
	};
	return (
		<details class="advanced agent-places">
			<summary>
				{t("hooks.wsl_title", { n: distros.length })}
				<Icon name="chevron-down" size={14} />
			</summary>
			<p class="hint">{t("hooks.wsl_hint")}</p>
			<ul class="hook-rows">
				{distros.map((d) => {
					const state = overall(d);
					const names = Object.keys(d.agents).map((a) => (a === "claude" ? "Claude Code" : "Codex"));
					return (
						<li class="hook-row" key={d.distro + d.home}>
							<span class="hook-icon">
								<Icon name="terminal" size={18} />
							</span>
							<div class="hook-main">
								<p class="hook-name">
									<strong>{t("hooks.wsl_name", { name: d.distro })}</strong>
									<span class={`hook-state st-${state}`}>{t(STATUS[state])}</span>
								</p>
								<code class="agent-hook-path">
									{d.home} · {names.join(", ")}
								</code>
								{note?.distro === d.distro && (
									<p class={`hint${note.warn ? " warn" : ""}`} role={note.warn ? "alert" : "status"}>
										{note.text}
									</p>
								)}
							</div>
							<div class="hook-acts">
								{state !== "installed" && state !== "error" && (
									<button type="button" class="btn" disabled={busy !== ""} onClick={() => void change(d.distro, false)}>
										{state === "outdated" ? t("hooks.update_hooks") : t("hooks.install_hooks")}
									</button>
								)}
								{state !== "absent" && (
									<button type="button" class="btn ghost" disabled={busy !== ""} onClick={() => void change(d.distro, true)}>
										{t("hooks.remove_dashhub_hooks")}
									</button>
								)}
							</div>
						</li>
					);
				})}
			</ul>
		</details>
	);
}

function OtherPcs() {
	const [pcs, setPcs] = useState<Pc[]>([]);
	const [name, setName] = useState("");
	const [added, setAdded] = useState<Added | null>(null);
	const [error, setError] = useState("");
	const [busy, setBusy] = useState(false);
	const [copied, setCopied] = useState(false);
	useEffect(() => {
		api<{ pcs: Pc[] }>("GET", "/api/admin/agents/remote").then(
			(r) => setPcs(r.pcs),
			() => setPcs([]),
		);
	}, []);
	const add = async (e: Event) => {
		e.preventDefault();
		if (!name.trim()) {
			setError(t("hooks.name_the_pc_first"));
			return;
		}
		setBusy(true);
		setError("");
		try {
			const r = await api<Added>("POST", "/api/admin/agents/remote", { name: name.trim() });
			setAdded(r);
			setPcs(r.pcs);
			setName("");
		} catch (err) {
			setError((err as Error).message);
		} finally {
			setBusy(false);
		}
	};
	const remove = async (pc: Pc) => {
		setBusy(true);
		try {
			setPcs((await api<{ pcs: Pc[] }>("DELETE", `/api/admin/agents/remote/${encodeURIComponent(pc.id)}`)).pcs);
			if (added?.id === pc.id) setAdded(null);
		} finally {
			setBusy(false);
		}
	};
	const snippet = added ? JSON.stringify(added.settings, null, 2) : "";
	const copy = async () => {
		await navigator.clipboard.writeText(snippet);
		setCopied(true);
		setTimeout(() => setCopied(false), 1600);
	};
	return (
		<details class="advanced agent-places" open={pcs.length > 0 || undefined}>
			<summary>
				{t("hooks.other_pcs", { n: pcs.length })}
				<Icon name="chevron-down" size={14} />
			</summary>
			<p class="hint">{t("hooks.other_pcs_hint")}</p>
			<form class="row" onSubmit={(e) => void add(e)}>
				<input
					value={name}
					maxLength={40}
					placeholder={t("hooks.pc_name_example")}
					aria-label={t("hooks.pc_name")}
					onInput={(e) => setName(e.currentTarget.value)}
				/>
				<button type="submit" class="btn" disabled={busy}>
					{t("hooks.add_pc")}
				</button>
			</form>
			{error && (
				<p class="hint warn" role="alert">
					{error}
				</p>
			)}
			{added && (
				<div class="agent-snippet">
					<p class="hint" role="status">
						{t("hooks.paste_these_settings", { name: added.name })}
					</p>
					<textarea readOnly rows={8} value={snippet} aria-label={t("hooks.settings_for", { name: added.name })} onFocus={(e) => e.currentTarget.select()} />
					<div class="row">
						<button type="button" class="btn" onClick={() => void copy()}>
							<Icon name={copied ? "check" : "copy"} size={16} />
							{copied ? t("access.copied") : t("access.copy")}
						</button>
						<span class="hint">{t("hooks.key_shown_once")}</span>
					</div>
				</div>
			)}
			{pcs.length > 0 && (
				<ul class="hook-rows">
					{pcs.map((pc) => (
						<li class="hook-row" key={pc.id}>
							<span class="hook-icon">
								<Icon name="computer" size={18} />
							</span>
							<div class="hook-main">
								<p class="hook-name">
									<strong>{pc.name}</strong>
								</p>
							</div>
							<div class="hook-acts">
								<button type="button" class="btn ghost" disabled={busy} onClick={() => void remove(pc)}>
									{t("hooks.remove_pc")}
								</button>
							</div>
						</li>
					))}
				</ul>
			)}
		</details>
	);
}

export function AgentPlaces() {
	return (
		<>
			<WslAgents />
			<OtherPcs />
		</>
	);
}
