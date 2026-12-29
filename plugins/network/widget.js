const { html, live: state = window.DashHub.state, registerWidget, run, render, Empty, Icon, t, locale, editing } = window.DashHub;

const STATUS = { up: "network.status_up", down: "network.status_down", unknown: "network.status_unknown" };

function spark(history) {
  const max = Math.max(1, ...history.filter((v) => v != null));
  const step = 100 / Math.max(1, history.length - 1);
  let d = "";
  let pen = false;
  history.forEach((v, i) => {
    if (v == null) return void (pen = false);
    d += `${pen ? "L" : "M"}${(i * step).toFixed(1)} ${(19 - (v / max) * 18).toFixed(1)}`;
    pen = true;
  });
  return d;
}

const slug = (s) =>
  s
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "_")
    .replace(/^_+|_+$/g, "");

function Monitor({ w }) {
  const all = state.value.network?.targets ?? {};
  const picked = (w.targets ?? []).map((x) => all[slug(x)]).filter(Boolean);
  const targets = w.targets?.length ? picked : Object.values(all);
  if (!targets.length) {
    return html`<${Empty} icon="wifi" title=${t("network.no_targets")} hint=${t("network.no_targets_hint")} />`;
  }
  return html` <ul class="net">
		${targets.map(
      (x) =>
        html` <li key=${x.name} class=${`net-row ${x.status}`}>
					<span class="net-dot" role="img" aria-label=${t(STATUS[x.status])} />
					<span class="net-name">${x.name}</span>
					<span class="net-ms">${x.latency == null ? "-" : t("network.ms", { ms: Math.round(x.latency) })}</span>
					<span class="net-loss">${x.kind === "icmp" ? t("network.loss", { loss: Math.round(x.loss ?? 0) }) : t("network.failed", { count: x.failed })}</span>
					<svg class="net-spark" viewBox="0 0 100 20" preserveAspectRatio="none" aria-hidden="true">
						<path d=${spark(x.history)} />
					</svg>
				</li>`
    )}
	</ul>`;
}

function Stat({ w, text, bad }) {
  const x = state.value.network?.targets?.[slug(w.target ?? "")];
  if (!w.target) {
    return html`<${Empty} icon="wifi" title=${t("network.no_address")} hint=${t("network.no_address_hint")} />`;
  }
  return html` <div class=${`net-stat ${x?.status ?? "unknown"}`}>
		<span class=${`net-big${x && bad(x) ? " bad" : ""}`} data-fit>${x ? text(x) : "-"}</span>
		<span class="net-name">${w.label || w.target}</span>
	</div>`;
}

const Latency = ({ w }) => html`<${Stat} w=${w} bad=${(x) => x.status === "down"} text=${(x) => (x.latency == null ? "-" : t("network.ms", { ms: Math.round(x.latency) }))} />`;

const Loss = ({ w }) =>
  html`<${Stat} w=${w} bad=${(x) => (x.loss ?? x.failed) > 0} text=${(x) => (x.kind === "icmp" ? `${Math.round(x.loss ?? 0)}%` : t("network.failed", { count: x.failed }))} />`;

function Service({ w }) {
  if (!w.target) {
    return html`<${Empty} icon="wifi" title=${t("network.no_address")} hint=${t("network.no_address_hint")} />`;
  }
  const x = state.value.network?.targets?.[slug(w.target)];
  const status = x?.status ?? "unknown";
  const ms = x?.latency == null ? null : t("network.ms", { ms: Math.round(x.latency) });
  const line = [t(STATUS[status]), w.note?.trim(), ms].filter(Boolean).join(" · ");
  return html` <div class=${`net-svc ${status}`}>
		<span class="net-svc-art"><${Icon} name=${w.icon || "globe"} size=${24} /></span>
		<span class="net-svc-text">
			<span class="net-svc-name">${render(w.title ?? "", state.value).trim() || w.target.replace(/^https:\/\//, "")}</span>
			<span class="net-svc-line">${line}</span>
		</span>
		<span class="net-svc-mark" role="img" aria-label=${t(STATUS[status])}>
			${status !== "unknown" && html`<${Icon} name=${status === "up" ? "check" : "x"} size=${14} />`}
		</span>
	</div>`;
}

const PHASE = { ping: "network.testing_ping", download: "network.testing_download", upload: "network.testing_upload" };
const when = (at) => at && at.slice(0, 11) + new Date(`2000-01-01T${at.slice(11)}`).toLocaleTimeString(locale(), { hour: "2-digit", minute: "2-digit" });
const rate = (v) => (v == null ? "-" : v.toLocaleString(locale(), { maximumFractionDigits: v >= 100 ? 0 : 1 }));

function Speed({ w }) {
  const s = state.value.network_speed ?? {};
  const start = () => !editing.value && run(w, "network.speedtest", {});
  if (s.running) {
    const percent = s.percent ?? 0;
    return html` <div class="net-speed is-running">
			<span class="net-speed-phase" aria-live="polite">${t(PHASE[s.phase] ?? PHASE.ping)}</span>
			<span class="net-big" data-fit>${s.phase === "ping" ? "-" : rate(s.live)}<small> Mb/s</small></span>
			<span class="net-speed-bar" role="progressbar" aria-label=${t(PHASE[s.phase] ?? PHASE.ping)} aria-valuemin="0" aria-valuemax="100" aria-valuenow=${percent}>
				<span style=${{ width: `${percent}%` }} />
			</span>
		</div>`;
  }
  return html` <div class="net-speed">
		<div class="net-speed-main">
			<span class="net-speed-label">${t("network.download")}</span>
			<span class="net-big" data-fit>${rate(s.down)}<small> Mb/s</small></span>
		</div>
		<div class="net-speed-side">
			<span><span class="net-speed-label">${t("network.upload")}</span> ${rate(s.up)} Mb/s</span>
			<span><span class="net-speed-label">${t("network.ping")}</span> ${s.ping == null ? "-" : t("network.ms", { ms: Math.round(s.ping) })}</span>
		</div>
		${
      s.error
        ? html`<span class="net-speed-error">${s.error}</span>`
        : s.time
          ? html`<span class="net-speed-label">${s.server ? html`<span class="net-speed-when">${when(s.time)} - </span>${s.server}` : when(s.time)}</span>`
          : null
    }
		<button class="net-speed-button" onClick=${start}>
			<${Icon} name="speed" size=${18} />
			<span>${t("network.speed_test")}</span>
		</button>
	</div>`;
}

registerWidget("network.monitor", Monitor);
registerWidget("network.latency", Latency);
registerWidget("network.loss", Loss);
registerWidget("network.speed", Speed);
registerWidget("network.service", Service);
