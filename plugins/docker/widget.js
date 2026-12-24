const { html, hooks, live: state = window.DashHub.state, registerWidget, run, Key, Empty, Icon, openSheet, t, locale, editing } = window.DashHub;

const ARM_MS = 4000;
const STATES = ["created", "running", "paused", "restarting", "removing", "exited", "dead"];

function size(bytes) {
  if (bytes == null) return "";
  const gb = bytes / 2 ** 30;
  const n = (gb >= 1 ? gb : bytes / 2 ** 20).toLocaleString(locale(), { maximumFractionDigits: gb >= 1 ? 1 : 0 });
  return t(gb >= 1 ? "docker.n_gb" : "docker.n_mb", { n });
}

const percent = (n) => (n == null ? "" : `${n.toLocaleString(locale(), { maximumFractionDigits: n < 10 ? 1 : 0 })} %`);

function mood(c) {
  if (c.health === "unhealthy" || c.state === "restarting" || c.state === "dead") return "bad";
  return c.state === "running" ? "up" : "off";
}

function stateText(c) {
  if (c.health === "unhealthy") return t("docker.unhealthy");
  return STATES.includes(c.state) ? t(`docker.state_${c.state}`) : c.state;
}

function Row({ c }) {
  return html`
    <li class=${`docker-row is-${mood(c)}`}>
      <span class="docker-dot" aria-hidden="true"></span>
      <span class="docker-name">${c.name}</span>
      <span class="docker-num">${c.state === "running" ? percent(c.cpu) : stateText(c)}</span>
      <span class="docker-num docker-mem">${c.state === "running" ? size(c.mem) : ""}</span>
    </li>`;
}

function Containers({ w }) {
  const s = state.value.docker;
  if (!s) return html`<${Empty} icon="layers" title=${t("docker.docker_is_off")} hint=${t("docker.turn_it_on")} />`;
  if (!s.connected) return html`<${Empty} icon="layers" title=${t("docker.not_connected")} hint=${t("docker.see_extensions")} />`;
  if (!s.total) return html`<${Empty} icon="layers" title=${t("docker.no_container")} hint=${t("docker.no_container_hint")} />`;
  const rows = w.only_running ? s.containers.filter((c) => c.state === "running") : s.containers;
  const bad = s.containers.filter((c) => mood(c) === "bad").length;
  return html`
    <${Key} class=${`docker${bad ? " is-bad" : ""}`} label=${t("docker.summary", { running: s.running, total: s.total })}
      onPress=${() => openSheet(Sheet, { w })}>
      <div class="docker-in">
        <div class="docker-head">
          <span class="docker-led" aria-hidden="true"></span>
          <span class="docker-big" data-fit>${s.running}/${s.total}</span>
          <span class="docker-small" data-fit>${bad ? t("docker.n_need_a_look", { n: bad }) : t("docker.running")}</span>
        </div>
        <ul class="docker-list">${rows.map((c) => html`<${Row} key=${c.id} c=${c} />`)}</ul>
      </div>
    <//>`;
}

function Power({ w, c, what, icon }) {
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
    run(w, "docker.power", { container: c.name, what });
  };
  return html`
    <button class=${`docker-power${armed ? " is-armed" : ""}`} onClick=${press}>
      <${Icon} name=${icon} size=${18} />${armed ? t(`docker.tap_again_to_${what}`) : t(`docker.${what}`)}
    </button>`;
}

function Sheet({ w }) {
  const s = state.value.docker;
  const containers = s?.containers ?? [];
  return html`
    <div class="sheet-body docker-sheet">
      <h2 class="sheet-title">${t("docker.name")}</h2>
      <p class="sheet-sub">${s ? t("docker.summary", { running: s.running, total: s.total }) : ""}</p>
      <ul class="docker-cards">
        ${containers.map((c) => html`
          <li key=${c.id} class=${`docker-card is-${mood(c)}`}>
            <div class="docker-card-top">
              <span class="docker-dot" aria-hidden="true"></span>
              <span class="docker-name">${c.name}</span>
              <span class="docker-num">${stateText(c)}</span>
            </div>
            <p class="docker-facts">
              <span>${c.image}</span>
              ${c.cpu != null && html`<span>${t("docker.cpu", { n: percent(c.cpu) })}</span>`}
              ${c.mem != null && html`<span>${t("docker.memory", { n: size(c.mem) })}</span>`}
            </p>
            <div class="docker-actions">
              ${c.state === "running" || c.state === "restarting" || c.state === "paused"
                ? html`<${Power} w=${w} c=${c} what="restart" icon="refresh" /><${Power} w=${w} c=${c} what="stop" icon="stop" />`
                : html`<${Power} w=${w} c=${c} what="start" icon="play" />`}
            </div>
          </li>`)}
      </ul>
    </div>`;
}

registerWidget("docker.containers", Containers);
