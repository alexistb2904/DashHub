const { html, live: state = window.DashHub.state, registerWidget, Empty, t, now } = window.DashHub;

function ago(seconds) {
  const s = Math.max(60, Math.round(seconds));
  if (s < 5400) return t("tailscale.n_minutes", { n: Math.round(s / 60) });
  if (s < 172800) return t("tailscale.n_hours", { n: Math.round(s / 3600) });
  return t("tailscale.n_days", { n: Math.round(s / 86400) });
}

function note(d) {
  if (d.self) return t("tailscale.this_device");
  if (d.online) return d.ip;
  return d.last_seen ? t("tailscale.seen_ago", { time: ago(now() - d.last_seen) }) : t("tailscale.offline");
}

function Devices({ w }) {
  const s = state.value.tailscale;
  if (!s) return html`<${Empty} icon="devices" title=${t("tailscale.tailscale_is_off")} hint=${t("tailscale.turn_it_on")} />`;
  if (!s.connected) return html`<${Empty} icon="devices" title=${t("tailscale.not_connected")} hint=${t("tailscale.see_extensions")} />`;
  const rows = w.only_online ? s.devices.filter((d) => d.online) : s.devices;
  return html`
    <div class="tailscale" role="group" aria-label=${t("tailscale.summary", { online: s.online, total: s.total })}>
      <div class="tailscale-head">
        <span class="tailscale-big" data-fit>${s.online}/${s.total}</span>
        <span class="tailscale-small">${t("tailscale.online")}</span>
      </div>
      <ul class="tailscale-list">
        ${rows.map(
          (d) => html`
          <li key=${d.name + d.ip} class=${`tailscale-row${d.online ? " is-on" : ""}`}>
            <span class="tailscale-dot" aria-hidden="true"></span>
            <span class="tailscale-name" data-fit="0.8">${d.name}</span>
            <span class="tailscale-os">${d.os}</span>
            <span class="tailscale-note">${note(d)}</span>
          </li>`
        )}
      </ul>
    </div>`;
}

registerWidget("tailscale.devices", Devices);
