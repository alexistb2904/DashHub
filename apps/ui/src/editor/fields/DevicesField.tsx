import { useEffect, useId, useRef, useState } from "preact/hooks";
import { t } from "../../core/i18n";
import { Icon } from "../../core/icons";
import { api, type Field } from "../../core/store";

type Device = { id: string; label: string; detail?: string; icon?: string; address?: string; via?: string; online?: boolean; own_name?: string };
type Net = { name: string; ip?: string; kind?: string };
type Detected = { devices?: Device[]; scanned?: Net[]; scanning?: boolean };

const POLL = 2000;
const NET_ICON: Record<string, string> = { lan: "wifi", vpn: "shield", tailscale: "devices" };

function netName(n: Net) {
	const kind = n.kind && t(`editor.net_${n.kind}`) !== `editor.net_${n.kind}` ? t(`editor.net_${n.kind}`) : "";
	return kind && kind.toLowerCase() !== n.name.toLowerCase() ? `${n.name} (${kind})` : n.name;
}

// What an extension found on the network, read only except for the names. The plugin rescans when asked with ?refresh=1 and answers once done.
export function DevicesField({ field }: { field: Field }) {
	const head = `dv-${useId().replace(/[^a-z0-9]/gi, "")}`;
	const [data, setData] = useState<Detected | null>(null);
	const [error, setError] = useState("");
	const [busy, setBusy] = useState(true);
	const [round, setRound] = useState(0);
	const [draft, setDraft] = useState<{ id: string; name: string } | null>(null);
	const closed = useRef(false);
	const url = field.url ?? "";
	const rename = async () => {
		// Closing the input blurs it, which would save again, or save after Escape.
		if (!draft || closed.current) return;
		closed.current = true;
		setDraft(null);
		try {
			const out = await api<{ errors?: string[] }>("POST", "/api/admin/run", { actions: [{ do: field.rename, light: draft.id, name: draft.name }] });
			if (out.errors?.length) return setError(out.errors[0]);
			setData((d) => d && { ...d, devices: d.devices?.map((x) => (x.id === draft.id ? { ...x, label: draft.name.trim() || x.own_name || x.label } : x)) });
		} catch (e) {
			setError((e as Error).message);
		}
	};
	useEffect(() => {
		const stop = new AbortController();
		let timer = 0;
		const load = (refresh: boolean) => {
			setBusy(true);
			api<Detected>("GET", refresh ? `${url}${url.includes("?") ? "&" : "?"}refresh=1` : url, undefined, stop.signal)
				.then((out) => {
					if (stop.signal.aborted) return;
					setData(out ?? {});
					setError("");
					if (out?.scanning) timer = window.setTimeout(() => load(false), POLL);
					else setBusy(false);
				})
				.catch((e: Error) => {
					if (stop.signal.aborted) return;
					setError(e.message);
					setBusy(false);
				});
		};
		load(round > 0);
		return () => {
			stop.abort();
			clearTimeout(timer);
		};
	}, [url, round]);
	const devices = data?.devices ?? [];
	const nets = data?.scanned ?? [];
	const status = busy ? t("editor.devices_searching") : data && !error ? t("editor.devices_count", { n: devices.length }) : "";
	return (
		<section class="field detect" aria-labelledby={head}>
			<div class="detect-head">
				<span class="label" id={head}>
					{field.label}
				</span>
				<span class="detect-status" aria-live="polite">
					{status}
				</span>
				<button type="button" class="btn ghost" aria-disabled={busy} onClick={() => busy || setRound(round + 1)}>
					<span class={busy ? "detect-spin" : undefined}>
						<Icon name="refresh" size={14} />
					</span>
					{t("editor.devices_refresh")}
				</button>
			</div>
			{error && (
				<span class="hint warn field-error" role="alert">
					<Icon name="alert" size={14} />
					{t("editor.devices_failed")} {error}
				</span>
			)}
			{devices.length > 0 && (
				<ul class="detect-list">
					{devices.map((d) => (
						<li key={d.id} class={`detect-row${d.online === false ? " off" : ""}`}>
							<span class="detect-icon">
								<Icon name={d.icon || "devices"} size={18} />
							</span>
							<span class="detect-main">
								<span class="detect-name">
									{d.online !== undefined && <span class={`dot${d.online ? " on" : ""}`} aria-hidden="true" />}
									{draft?.id === d.id ? (
										<input
											type="text"
											class="detect-rename"
											value={draft.name}
											maxLength={60}
											placeholder={d.own_name}
											aria-label={t("sounds.rename")}
											ref={(el) => {
												if (el && !el.dataset.ready) {
													el.dataset.ready = "1";
													el.focus();
													el.select();
												}
											}}
											onInput={(e) => setDraft({ id: d.id, name: e.currentTarget.value })}
											onKeyDown={(e) => {
												if (e.key === "Enter") {
													e.preventDefault();
													rename();
												} else if (e.key === "Escape") {
													e.preventDefault();
													e.stopPropagation();
													closed.current = true;
													setDraft(null);
												}
											}}
											onBlur={rename}
										/>
									) : (
										<span>{d.label}</span>
									)}
									{d.online !== undefined && <span class="sr">{t(d.online ? "editor.devices_online" : "editor.devices_offline")}</span>}
								</span>
								{(d.detail || d.address || d.via) && (
									<span class="detect-sub">
										<span class="detect-text">
											{d.detail}
											{d.detail && d.address && " · "}
											{d.address && <span class="detect-addr">{d.address}</span>}
										</span>
										{d.via && (
											<span class="detect-via" title={t("editor.devices_via", { name: d.via })}>
												<span class="sr">{t("editor.devices_via", { name: d.via })}</span>
												<span aria-hidden="true">{d.via}</span>
											</span>
										)}
									</span>
								)}
							</span>
							{field.rename && d.own_name && draft?.id !== d.id && (
								<button
									type="button"
									class="mini"
									aria-label={`${t("sounds.rename")} ${d.label}`}
									title={t("sounds.rename")}
									onClick={() => {
										closed.current = false;
										setDraft({ id: d.id, name: d.label });
									}}>
									<Icon name="edit" size={15} />
								</button>
							)}
						</li>
					))}
				</ul>
			)}
			{data && !busy && !error && devices.length === 0 && (
				<div class="detect-empty">
					<Icon name="search" size={18} />
					<p>
						<strong>{t("editor.devices_none")}</strong> {t("editor.devices_none_hint")}
					</p>
				</div>
			)}
			{data && (
				<p class="hint detect-nets">
					{nets.length ? t("editor.devices_looked_on") : t("editor.devices_no_network")}
					{nets.map((n) => (
						<span key={`${n.name}${n.ip}`} class="detect-net">
							<Icon name={NET_ICON[n.kind ?? ""] ?? "wifi"} size={12} />
							{netName(n)}
							{n.ip && <span class="detect-addr">{n.ip}</span>}
						</span>
					))}
				</p>
			)}
		</section>
	);
}
