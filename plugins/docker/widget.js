const { html, hooks, live: state = window.DashHub.state, registerWidget, run, Key, Empty, Icon, openSheet, t, locale, editing, access } = window.DashHub;

const ARM_MS = 4000;
const LOGS_MS = 3000;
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

const summary = (s) => [t("docker.summary", { running: s.running, total: s.total }), s.updates > 0 && t("docker.n_updates", { n: s.updates })].filter(Boolean).join(", ");

function Row({ c }) {
  return html`
    <li class=${`docker-row is-${mood(c)}`}>
      <span class="docker-dot" aria-hidden="true"></span>
      <span class="docker-name">${c.name}</span>
      <span class="docker-num">${c.update && html`<${Icon} name="download" size=${14} />`}${c.state === "running" ? percent(c.cpu) : stateText(c)}</span>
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
    <${Key} class=${`docker${bad ? " is-bad" : ""}`} label=${summary(s)}
      onPress=${() => openSheet(Fresh, { w, n: ++sheets })}>
      <div class="docker-in">
        <div class="docker-head">
          <span class="docker-led" aria-hidden="true"></span>
          <span class="docker-big" data-fit>${s.running}/${s.total}</span>
          <span class="docker-small" data-fit>${bad ? t("docker.n_need_a_look", { n: bad }) : s.updates ? t("docker.n_updates", { n: s.updates }) : t("docker.running")}</span>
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

function when(at) {
  const day = new Date(at * 1000);
  const time = day.toLocaleTimeString(locale());
  return day.toDateString() === new Date().toDateString() ? time : `${day.toLocaleDateString(locale(), { day: "numeric", month: "short" })} ${time}`;
}

function Logs({ c, onBack }) {
  const [got, setGot] = hooks.useState(null);
  const box = hooks.useRef(null);
  const back = hooks.useRef(null);
  const follow = hooks.useRef(true);
  hooks.useEffect(() => {
    back.current.focus();
    const stop = new AbortController();
    let timer;
    const load = async () => {
      // A closed sheet stays in the page.
      if (!document.hidden && !box.current?.closest("[inert]")) {
        const next = await fetch(`/p/docker/logs?container=${encodeURIComponent(c.id)}`, { signal: stop.signal, cache: "no-store" })
          .then((r) => (r.ok ? r.json() : null))
          .catch(() => null);
        if (stop.signal.aborted) return;
        setGot((old) => next ?? { lines: old?.lines ?? [], error: t("docker.cant_read_logs") });
      }
      timer = setTimeout(load, LOGS_MS);
    };
    load();
    return () => {
      stop.abort();
      clearTimeout(timer);
    };
  }, [c.id]);
  hooks.useLayoutEffect(() => {
    if (follow.current) box.current.scrollTop = box.current.scrollHeight;
  }, [got]);
  const onScroll = (e) => {
    const el = e.currentTarget;
    follow.current = el.scrollHeight - el.scrollTop - el.clientHeight < 40;
  };
  const note = !got ? t("docker.loading") : got.error || (got.lines.length ? "" : t("docker.no_logs"));
  return html`
    <div class="sheet-body docker-sheet">
      <div class="docker-back">
        <button ref=${back} aria-label=${t("docker.back")} onClick=${onBack}><${Icon} name="chevron-left" size=${24} /></button>
        <h2 class="sheet-title">${t("docker.logs_of", { name: c.name })}</h2>
      </div>
      ${note && html`<p class="docker-note" role="status">${note}</p>`}
      <ol class="docker-logs" ref=${box} tabindex="0" aria-label=${t("docker.logs")} onScroll=${onScroll}>
        ${got?.lines.map((l, i) => html`<li key=${i}>${l.at != null && html`<time>${when(l.at)}</time>`}<span>${l.text}</span></li>`)}
      </ol>
    </div>`;
}

function Updates({ w, s }) {
  const text = s.checking ? t("docker.checking") : s.updates ? t("docker.n_updates", { n: s.updates }) : s.unchecked ? "" : t("docker.up_to_date");
  return html`
    <div class="docker-updates">
      <p role="status">${text}${!s.checking && s.unchecked > 0 && html`<small>${t("docker.n_unchecked", { n: s.unchecked })}</small>`}</p>
      <button class="docker-power" disabled=${s.checking} onClick=${() => run(w, "docker.check_updates")}>
        <${Icon} name="refresh" size=${18} />${t("docker.check_for_updates")}
      </button>
    </div>`;
}

let sheets = 0;
const Fresh = ({ w, n }) => html`<${Sheet} key=${n} w=${w} />`;

function Sheet({ w }) {
  const [reading, setReading] = hooks.useState(null);
  const s = state.value.docker;
  const containers = s?.containers ?? [];
  if (reading) return html`<${Logs} c=${reading} onBack=${() => setReading(null)} />`;
  return html`
    <div class="sheet-body docker-sheet">
      <h2 class="sheet-title">${t("docker.name")}</h2>
      <p class="sheet-sub">${s ? t("docker.summary", { running: s.running, total: s.total }) : ""}</p>
      ${s?.connected && s.looking && s.total > 0 && html`<${Updates} w=${w} s=${s} />`}
      <ul class="docker-cards">
        ${containers.map(
          (c) => html`
          <li key=${c.id} class=${`docker-card is-${mood(c)}`}>
            <div class="docker-card-top">
              <span class="docker-dot" aria-hidden="true"></span>
              <span class="docker-name">${c.name}</span>
              <span class="docker-num">${stateText(c)}</span>
            </div>
            <p class="docker-facts">
              <span>${c.image}</span>
              ${c.update && html`<span class="docker-new"><${Icon} name="download" size=${14} />${t("docker.update_available")}</span>`}
              ${c.cpu != null && html`<span>${t("docker.cpu", { n: percent(c.cpu) })}</span>`}
              ${c.mem != null && html`<span>${t("docker.memory", { n: size(c.mem) })}</span>`}
            </p>
            <div class="docker-actions">
              ${
                c.state === "running" || c.state === "restarting" || c.state === "paused"
                  ? html`<${Power} w=${w} c=${c} what="restart" icon="refresh" /><${Power} w=${w} c=${c} what="stop" icon="stop" />`
                  : html`<${Power} w=${w} c=${c} what="start" icon="play" />`
              }
              ${access.value !== "view" && html`<button class="docker-power" onClick=${() => setReading(c)}><${Icon} name="terminal" size=${18} />${t("docker.logs")}</button>`}
            </div>
          </li>`
        )}
      </ul>
    </div>`;
}

registerWidget("docker.containers", Containers);
