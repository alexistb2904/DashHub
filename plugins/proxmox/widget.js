const { html, hooks, live: state = window.DashHub.state, registerWidget, run, Key, Empty, Icon, openSheet, t, locale, editing } = window.DashHub;

const ARM_MS = 4000;
const STATES = ["running", "stopped", "paused"];

function size(bytes) {
  if (bytes == null) return "";
  const gb = bytes / 2 ** 30;
  const n = (gb >= 1 ? gb : bytes / 2 ** 20).toLocaleString(locale(), { maximumFractionDigits: gb >= 1 ? 1 : 0 });
  return t(gb >= 1 ? "proxmox.n_gb" : "proxmox.n_mb", { n });
}

const percent = (n) => (n == null ? "" : `${n.toLocaleString(locale(), { maximumFractionDigits: n < 10 ? 1 : 0 })} %`);
const mood = (g) => (g.status === "running" ? "up" : g.status === "stopped" ? "off" : "bad");
const stateText = (g) => (STATES.includes(g.status) ? t(`proxmox.state_${g.status}`) : g.status);

function Row({ g }) {
  return html`
    <li class=${`proxmox-row is-${mood(g)}`}>
      <span class="proxmox-dot" aria-hidden="true"></span>
      <span class="proxmox-name" data-fit="0.8">${g.name}</span>
      <span class="proxmox-num">${g.status === "running" ? percent(g.cpu) : stateText(g)}</span>
      <span class="proxmox-num proxmox-mem">${g.status === "running" ? size(g.mem) : ""}</span>
    </li>`;
}

function Guests({ w }) {
  const s = state.value.proxmox;
  if (!s) return html`<${Empty} icon="computer" title=${t("proxmox.proxmox_is_off")} hint=${t("proxmox.turn_it_on")} />`;
  if (!s.connected) return html`<${Empty} icon="computer" title=${t("proxmox.not_connected")} hint=${t("proxmox.see_extensions")} />`;
  if (!s.total) return html`<${Empty} icon="computer" title=${t("proxmox.no_guest")} hint=${t("proxmox.no_guest_hint")} />`;
  const rows = w.only_running ? s.guests.filter((g) => g.status === "running") : s.guests;
  const bad = s.guests.filter((g) => mood(g) === "bad").length;
  return html`
    <${Key} class=${`proxmox${bad ? " is-bad" : ""}`} label=${t("proxmox.summary", { running: s.running, total: s.total })}
      onPress=${() => openSheet(Sheet, { w })}>
      <div class="proxmox-in">
        <div class="proxmox-head">
          <span class="proxmox-led" aria-hidden="true"></span>
          <span class="proxmox-big" data-fit>${s.running}/${s.total}</span>
          <span class="proxmox-small" data-fit="0.8">${t("proxmox.running")}</span>
        </div>
        <ul class="proxmox-list">${rows.map((g) => html`<${Row} key=${g.id} g=${g} />`)}</ul>
      </div>
    <//>`;
}

function Power({ w, g, what, icon }) {
  const [armed, setArmed] = hooks.useState(false);
  hooks.useEffect(() => {
    if (!armed) return undefined;
    const id = setTimeout(() => setArmed(false), ARM_MS);
    return () => clearTimeout(id);
  }, [armed]);
  const press = () => {
    if (editing.value) return;
    if (what !== "start" && !armed) return setArmed(true);
    setArmed(false);
    run(w, "proxmox.power", { guest: g.id, what });
  };
  return html`
    <button class=${`proxmox-power${armed ? " is-armed" : ""}`} onClick=${press}>
      <${Icon} name=${icon} size=${18} />${armed ? t(`proxmox.tap_again_to_${what}`) : t(`proxmox.${what}`)}
    </button>`;
}

function Sheet({ w }) {
  const s = state.value.proxmox;
  const guests = s?.guests ?? [];
  return html`
    <div class="sheet-body proxmox-sheet">
      <h2 class="sheet-title">${t("proxmox.name")}</h2>
      <p class="sheet-sub">${s ? t("proxmox.summary", { running: s.running, total: s.total }) : ""}</p>
      <ul class="proxmox-cards">
        ${guests.map(
          (g) => html`
          <li key=${g.id} class=${`proxmox-card is-${mood(g)}`}>
            <div class="proxmox-card-top">
              <span class="proxmox-dot" aria-hidden="true"></span>
              <span class="proxmox-name" data-fit="0.8">${g.name}</span>
              <span class="proxmox-num">${stateText(g)}</span>
            </div>
            <p class="proxmox-facts">
              <span>${t(g.kind === "lxc" ? "proxmox.container_on" : "proxmox.vm_on", { id: g.id, node: g.node })}</span>
              ${g.status === "running" && g.cpu != null && html`<span>${t("proxmox.cpu", { n: percent(g.cpu) })}</span>`}
              ${g.status === "running" && g.mem != null && html`<span>${t("proxmox.memory", { n: size(g.mem), max: size(g.maxmem) })}</span>`}
            </p>
            <div class="proxmox-actions">
              ${
                g.status === "stopped"
                  ? html`<${Power} w=${w} g=${g} what="start" icon="play" />`
                  : html`<${Power} w=${w} g=${g} what="reboot" icon="refresh" /><${Power} w=${w} g=${g} what="shutdown" icon="power" />`
              }
            </div>
          </li>`
        )}
      </ul>
    </div>`;
}

registerWidget("proxmox.guests", Guests);
