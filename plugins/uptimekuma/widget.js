const { html, live: state = window.DashHub.state, registerWidget, Empty, Icon, t, locale } = window.DashHub;

const STATUS = ["up", "down", "pending", "maintenance"];

function Beats({ history }) {
  const step = 60 / 30;
  return html`<svg class="uptimekuma-beats" viewBox="0 0 60 16" preserveAspectRatio="none" aria-hidden="true">
    ${history.map((s, i) => html`<rect key=${i} class=${`is-${s}`} x=${60 - (history.length - i) * step} y="2" width=${step - 0.6} height="12" rx="0.6" />`)}
  </svg>`;
}

function note(m) {
  if (m.status === "up" && m.ping != null) return t("uptimekuma.ms", { n: m.ping });
  return STATUS.includes(m.status) ? t(`uptimekuma.status_${m.status}`) : t("uptimekuma.status_unknown");
}

function Row({ m }) {
  return html`
    <li class=${`uptimekuma-row is-${m.status}`}>
      <span class="uptimekuma-dot" aria-hidden="true"></span>
      <span class="uptimekuma-name" data-fit="0.8">${m.name}</span>
      <${Beats} history=${m.history} />
      <span class="uptimekuma-num">${note(m)}</span>
      <span class="uptimekuma-num uptimekuma-uptime">
        ${m.uptime == null ? "" : `${m.uptime.toLocaleString(locale(), { maximumFractionDigits: m.uptime >= 99.95 ? 0 : 1 })} %`}</span>
    </li>`;
}

function Status({ w }) {
  const s = state.value.uptimekuma;
  if (!s) return html`<${Empty} icon="pulse" title=${t("uptimekuma.kuma_is_off")} hint=${t("uptimekuma.turn_it_on")} />`;
  if (!s.connected) return html`<${Empty} icon="pulse" title=${t("uptimekuma.not_connected")} hint=${t("uptimekuma.see_extensions")} />`;
  if (!s.total) return html`<${Empty} icon="pulse" title=${t("uptimekuma.no_monitor")} hint=${t("uptimekuma.no_monitor_hint")} />`;
  const down = s.monitors.filter((m) => m.status === "down");
  const rows = w.only_down ? s.monitors.filter((m) => m.status !== "up") : s.monitors;
  const big = down.length === 1 ? down[0].name : down.length ? `${down.length}` : `${s.up}/${s.total}`;
  const small = down.length === 1 ? t("uptimekuma.is_down") : down.length ? t("uptimekuma.down") : t("uptimekuma.up");
  return html`
    <div class=${`uptimekuma${down.length ? " is-bad" : ""}`} role="group" aria-label=${s.title || t("uptimekuma.name")}>
      <div class="uptimekuma-head">
        <span class="uptimekuma-led" aria-hidden="true"></span>
        <span class="uptimekuma-big" data-fit>${big}</span>
        <span class="uptimekuma-small">${small}</span>
      </div>
      ${
        rows.length
          ? html`<ul class="uptimekuma-list">${rows.map((m) => html`<${Row} key=${m.id} m=${m} />`)}</ul>`
          : html`<p class="uptimekuma-calm"><${Icon} name="check" size=${16} />${t("uptimekuma.all_up")}</p>`
      }
    </div>`;
}

registerWidget("uptimekuma.status", Status);
