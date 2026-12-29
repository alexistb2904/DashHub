const { html, hooks, live: state = window.DashHub.state, registerWidget, run, Key, Empty, Icon, openSheet, t, locale, editing, now } = window.DashHub;

const ARM_MS = 4000;
const TWICE_MS = 500; // a double tap must not answer the question it opens
const BRAND = { synology: "Synology", truenas: "TrueNAS", unraid: "Unraid" };
const WORST = ["failed", "degraded", "check", "working", "ok", "offline"];

const fmt = (n, digits) => n.toLocaleString(locale(), { maximumFractionDigits: digits });
const pct = (n) => (n == null ? "-" : `${Math.floor(n)} %`);
const deg = (n) => (n == null ? "-" : `${n}°`);

function size(bytes, base = 1000) {
  if (bytes == null) return "";
  const tb = bytes / base ** 4;
  const n = tb >= 1 ? tb : bytes / base ** 3;
  return t(tb >= 1 ? "nas.n_tb" : "nas.n_gb", { n: fmt(n, n < 10 ? 1 : 0) });
}

function rate(bytes) {
  if (bytes == null) return "-";
  const mb = bytes / 1e6;
  return mb >= 1 || !bytes ? t("nas.n_mb_s", { n: fmt(mb, mb < 10 ? 1 : 0) }) : t("nas.n_kb_s", { n: fmt(bytes / 1e3, 0) });
}

function uptime(boot) {
  const m = Math.max(0, Math.floor((now() - boot) / 60));
  const d = Math.floor(m / 1440);
  return d ? t("nas.n_days", { n: d }) : m < 60 ? t("nas.n_min", { n: m }) : t("nas.n_hours", { n: Math.floor(m / 60) });
}

function useSize() {
  const [el, setEl] = hooks.useState(null);
  const [box, setBox] = hooks.useState({ w: 0, h: 0 });
  hooks.useLayoutEffect(() => {
    if (!el) return undefined;
    const watch = new ResizeObserver(([entry]) => {
      const w = Math.round(entry.contentRect.width),
        h = Math.round(entry.contentRect.height);
      setBox((old) => (old.w === w && old.h === h ? old : { w, h }));
    });
    watch.observe(el);
    return () => watch.disconnect();
  }, [el]);
  return [setEl, box];
}

const alertText = (a) => (a.kind === "own" ? a.text : t(`nas.alert_${a.kind}`, { name: a.name, n: a.n ?? "" }));
const tone = (u) => (!u.online ? "off" : u.health);
const why = (u) => {
  const text = t(`nas.problem_${u.problem}`);
  return text.charAt(0).toUpperCase() + text.slice(1);
};
const loading = (u) => !u.ready && (u.online || !u.problem);

function say(u, alerts) {
  if (loading(u)) return t("nas.looking");
  if (!u.online) return t(`nas.short_${u.problem === "off" || u.problem.startsWith("going_") ? u.problem : "setup"}`);
  if (!alerts.length) return t("nas.all_good");
  return alertText(alerts[0]) + (alerts.length > 1 ? ` +${alerts.length - 1}` : "");
}

function useUnits(w) {
  const s = state.value.nas;
  const kept = state.value.nas_storage;
  const wanted = String(w.unit ?? "").toLowerCase();
  const units = (s?.list ?? []).filter((u) => !wanted || u.slot === wanted || u.name.toLowerCase() === wanted);
  return { s, units, data: (u) => kept?.[u.slot] ?? { volumes: [], disks: [], alerts: [], apps: [] }, kept };
}

function missing({ s, units }) {
  if (!s) return html`<${Empty} icon="disk" title=${t("nas.nas_is_off")} hint=${t("nas.turn_it_on")} />`;
  if (!units.length) return html`<${Empty} icon="disk" title=${t(s.count ? "nas.this_one_is_gone" : "nas.no_nas")} hint=${t(s.count ? "nas.pick_another" : "nas.add_one")} />`;
  return null;
}

function Frame({ w, units, name, label, children }) {
  const cls = `nas nas-${name}`;
  if (w.expand === false) return html`<div class=${cls} role="group" aria-label=${label}>${children}</div>`;
  return html`<${Key} class=${cls} label=${label} onPress=${() => openSheet(Sheet, { w })}>${children}<//>`;
}

const Tank = ({ value, warm }) => html`<span class=${`nas-tank${warm ? " is-warm" : ""}`} aria-hidden="true"><i style=${{ transform: `scaleX(${(value ?? 0) / 100})` }} /></span>`;

const diskTone = (d, hot) => (d.state !== "ok" ? d.state : hot.has(d.name) ? "hot" : "ok");
const hotOnes = (alerts) => new Set(alerts.filter((a) => a.kind === "hot").map((a) => a.name));
const fullOnes = (alerts) => new Set(alerts.filter((a) => a.kind === "full").map((a) => a.name));

const VOLUME_ROW = 66;
const byWorst = (a, b) => WORST.indexOf(a.v.state) - WORST.indexOf(b.v.state) || (b.v.pct ?? 0) - (a.v.pct ?? 0);

function One({ u, d }) {
  const [ref, box] = useSize();
  const bays = hooks.useMemo(() => {
    const hot = hotOnes(d.alerts);
    return html`<span class="nas-rack" aria-hidden="true">${d.disks.slice(0, 24).map((x) => html`<i class=${`nas-slot is-${diskTone(x, hot)}`} />`)}</span>`;
  }, [d]);
  const spare = box.h - (box.h > 400 ? 330 : 1e4);
  const more = hooks.useMemo(() => {
    const cols = box.w >= 420 && d.volumes.length > 1 ? 2 : 1;
    const fit = Math.floor(spare / VOLUME_ROW) * cols;
    if (fit < 1 || d.volumes.length < 2) return null;
    const full = fullOnes(d.alerts);
    const list = d.volumes.map((v) => ({ v }));
    if (list.length > fit) list.sort(byWorst);
    return html`<ul class=${`nas-volumes-list${cols > 1 ? " is-wide" : ""}`}>${list.slice(0, fit).map(({ v }) => html`<${Volume} key=${v.id} v=${v} base=${u.base} full=${full.has(v.name)} />`)}</ul>`;
  }, [d, u.base, box]);
  return html`
    <div ref=${ref} class=${`nas-one is-${tone(u)}`}>
      <span class="nas-head"><i class="nas-led" /><span class="nas-name" data-fit="0.8">${u.name}</span>${u.temp != null && html`<span class="nas-side">${deg(u.temp)}</span>`}</span>
      <span class="nas-say">${say(u, d.alerts)}</span>
      ${
        u.total > 0 &&
        html`
        <span class="nas-space">
          <b data-fit>${size(u.total - u.used, u.base)}</b>
          <span class="nas-of" data-fit>${t("nas.free_of", { total: size(u.total, u.base) })}</span>
        </span>
        <${Tank} value=${u.pct} warm=${d.alerts.some((a) => a.kind === "full")} />`
      }
      ${d.disks.length > 0 && bays}
      ${more}
      ${
        u.online &&
        html`
        <span class="nas-live">
          <span><small>${t("nas.cpu")}</small><b>${pct(u.cpu)}</b></span>
          <span><small>${t("nas.memory")}</small><b>${pct(u.mem)}</b></span>
          <span class="nas-net"><small>${t("nas.down")}</small><b>${rate(u.down)}</b></span>
          <span class="nas-net"><small>${t("nas.up")}</small><b>${rate(u.up)}</b></span>
        </span>`
      }
    </div>`;
}

function Overview({ w }) {
  const all = useUnits(w);
  const [ref, box] = useSize();
  const none = missing(all);
  if (none) return none;
  const { units, data } = all;
  if (units.length === 1 && !units[0].online && !units[0].total) return html`<${Quiet} units=${units} data=${data} />`;
  const label = units.map((u) => `${u.name}: ${say(u, data(u).alerts)}`).join(". ");
  if (units.length === 1) return html`<${Frame} w=${w} name="overview" label=${label}><${One} u=${units[0]} d=${data(units[0])} /><//>`;
  const tight = units.length > Math.floor((box.h + 8) / 64);
  const fit = Math.max(1, Math.floor((box.h + 8) / (tight ? 42 : 64)));
  const order = units.length > fit ? [...units].sort((a, b) => (tone(a) === "ok") - (tone(b) === "ok")) : units;
  return html`
    <${Frame} w=${w} name="overview" label=${label}>
      <div ref=${ref} class=${`nas-many${tight ? " is-tight" : ""}`}>
        ${order.slice(0, fit).map(
          (u) => html`
          <div key=${u.slot} class=${`nas-unit is-${tone(u)}`}>
            <span class="nas-head"><i class="nas-led" /><span class="nas-name" data-fit="0.8">${u.name}</span>${tight && html`<span class="nas-say">${say(u, data(u).alerts)}</span>`}<span class="nas-side">${u.online ? pct(u.pct) : ""}</span></span>
            <${Tank} value=${u.online ? u.pct : 0} warm=${data(u).alerts.some((a) => a.kind === "full")} />
            ${!tight && html`<span class="nas-say">${say(u, data(u).alerts)}</span>`}
          </div>`
        )}
      </div>
    <//>`;
}

function volumeSay(v, base) {
  if (v.job && v.progress != null) return t(`nas.job_${v.job}`, { n: v.progress });
  if (v.state !== "ok") return t(`nas.state_${v.state}`);
  return v.total ? t("nas.n_free", { n: size(v.total - v.used, base) }) : "";
}

const Volume = ({ v, base, unit, full }) => html`
  <li class=${`nas-volume is-${v.state}`}>
    <span class="nas-row"><span class="nas-name" data-fit="0.8">${v.name}${unit && html` <small>${unit}</small>`}</span><span class="nas-side">${v.pct == null ? "" : pct(v.pct)}</span></span>
    <${Tank} value=${v.pct} warm=${full} />
    <span class="nas-row"><span class="nas-sub">${volumeSay(v, base)}</span>${v.total > 0 && html`<span class="nas-sub nas-right">${v.detail || size(v.total, base)}</span>`}</span>
  </li>`;

function Volumes({ w }) {
  const all = useUnits(w);
  const [ref, box] = useSize();
  const { units, data, kept } = all;
  const key = units.map((u) => `${u.slot}${u.name}${u.online}${u.ready}`).join();
  const list = hooks.useMemo(() => {
    const flat = units.flatMap((u) => {
      const d = data(u),
        full = fullOnes(d.alerts);
      return d.volumes.map((v) => ({ u, v, full: full.has(v.name) }));
    });
    const wide = box.w >= 420 && flat.length > 1 ? 2 : 1;
    const fit = Math.max(1, Math.floor((box.h + 10) / VOLUME_ROW)) * wide;
    if (flat.length > fit) flat.sort(byWorst);
    const rows = Math.ceil(Math.min(flat.length, fit) / wide);
    const k = Math.min(2.2, Math.max(1, Math.min(box.h / rows / 90, box.w / wide / 230)));
    return {
      flat,
      view: html`
      <ul class=${`nas-volumes-list${wide > 1 ? " is-wide" : ""}`} style=${{ "--k": k }}>
        ${flat.slice(0, fit).map((x) => html`<${Volume} key=${x.u.slot + x.v.id} v=${x.v} base=${x.u.base} unit=${units.length > 1 ? x.u.name : ""} full=${x.full} />`)}
      </ul>`,
    };
  }, [kept, key, box, w.unit]);
  const none = missing(all);
  if (none) return none;
  if (!list.flat.length) return html`<${Quiet} units=${units} data=${data} icon="pie-chart" text="nas.no_volume" />`;
  const label = list.flat.map(({ v, u }) => `${v.name}: ${pct(v.pct)}, ${volumeSay(v, u.base)}`).join(". ");
  return html`<${Frame} w=${w} name="volumes" label=${label}><div ref=${ref} class="nas-fill">${list.view}</div><//>`;
}

function Quiet({ units, data, icon, text }) {
  const u = units.find((x) => !x.online || !x.ready) ?? units[0];
  return html`<${Empty} icon=${u.online ? icon : "wifi-off"} title=${u.name} hint=${loading(u) ? t("nas.looking") : u.online ? t(text) : why(u)} />`;
}

function bayGrid(groups, w, h) {
  const count = groups.reduce((n, g) => n + g.disks.length, 0);
  const room = h - (groups.length > 1 ? groups.length * 20 : 0);
  let best = { cols: 1, score: -1, rows: count };
  for (let cols = 1; cols <= count; cols++) {
    const rows = groups.reduce((n, g) => n + Math.ceil(g.disks.length / cols), 0);
    const cw = w / cols,
      ch = room / rows;
    if (cw < 48) break;
    const score = Math.min(cw, ch * 0.9);
    if (score > best.score) best = { cols, score, rows };
  }
  return best;
}

const Bay = ({ d, hot }) => html`
  <span class=${`nas-bay is-${diskTone(d, hot)}`}>
    <b>${d.state === "failed" ? html`<${Icon} name="alert" size=${20} />` : deg(d.temp)}</b>
    <span class="nas-bay-name" data-fit="0.85">${d.name}</span>
    <span class="nas-bay-name nas-bay-more">${[d.model, size(d.size)].filter(Boolean).join(", ")}</span>
  </span>`;

function Disks({ w }) {
  const all = useUnits(w);
  const [ref, box] = useSize();
  const { units, data, kept } = all;
  const key = units.map((u) => `${u.slot}${u.name}${u.online}${u.ready}`).join();
  const view = hooks.useMemo(() => {
    let groups = units.map((u) => ({ u, disks: data(u).disks, hot: hotOnes(data(u).alerts) })).filter((g) => g.disks.length);
    const total = groups.reduce((n, g) => n + g.disks.length, 0);
    let grid = bayGrid(groups, box.w, box.h);
    let more = 0;
    if (box.h && grid.score < 40) {
      // Too many for this tile: the ones to look at come first, and the last bay counts the others.
      const flat = groups
        .flatMap((g) => g.disks.map((d) => ({ d, hot: g.hot })))
        .sort((a, b) => (diskTone(a.d, a.hot) === "ok") - (diskTone(b.d, b.hot) === "ok") || (b.d.temp ?? 0) - (a.d.temp ?? 0));
      const cols = Math.max(1, Math.floor(box.w / 52)),
        room = Math.max(1, cols * Math.max(1, Math.floor(box.h / 50)));
      const kept = flat.slice(0, total > room ? Math.max(1, room - 1) : room);
      more = total - kept.length;
      grid = { cols };
      groups = [{ u: null, disks: kept.map((x) => x.d), hot: new Set(kept.flatMap((x) => [...x.hot])) }];
    }
    return {
      total,
      bad: groups.flatMap((g) => g.disks.filter((d) => diskTone(d, g.hot) !== "ok")),
      body: groups.map(
        (g) => html`
      <section class="nas-group" key=${g.u?.slot ?? "all"} style=${{ flexGrow: Math.ceil(g.disks.length / grid.cols) }}>
        ${groups.length > 1 && html`<h3 class="nas-group-name">${g.u.name}</h3>`}
        <div class="nas-bays" style=${{ "--cols": Math.min(grid.cols, g.disks.length + (more ? 1 : 0)) }}>
          ${g.disks.map((d, i) => html`<${Bay} key=${i} d=${d} hot=${g.hot} />`)}
          ${more > 0 && html`<span class="nas-bay is-more"><b>+${more}</b></span>`}
        </div>
      </section>`
      ),
    };
  }, [kept, key, box, w.unit]);
  const none = missing(all);
  if (none) return none;
  if (!view.total) return html`<${Quiet} units=${units} data=${data} icon="layers" text="nas.no_disk" />`;
  const label = view.bad.length ? view.bad.map((d) => `${d.name}: ${t(`nas.disk_${d.state === "ok" ? "hot" : d.state}`)}`).join(". ") : t("nas.n_disks_fine", { n: view.total });
  return html`<${Frame} w=${w} name="disks" label=${label}><div ref=${ref} class="nas-fill">${view.body}</div><//>`;
}

function Power({ w, u, what, icon }) {
  const [armed, setArmed] = hooks.useState(0);
  hooks.useEffect(() => {
    if (!armed) return undefined;
    const id = setTimeout(() => setArmed(0), ARM_MS);
    return () => clearTimeout(id);
  }, [armed]);
  const press = () => {
    if (editing.value) return;
    if (!armed) return setArmed(performance.now());
    if (performance.now() - armed < TWICE_MS) return;
    setArmed(0);
    run(w, "nas.power", { nas: u.slot, what });
  };
  return html`<button class=${`nas-power${armed ? " is-armed" : ""}`} onClick=${press}><${Icon} name=${icon} size=${18} />${t(armed ? `nas.tap_again_${what}` : `nas.${what === "restart" ? "restart" : "shut_down"}`)}</button>`;
}

const Fact = ({ label, value }) => value && value !== "-" && html`<div><dt>${label}</dt><dd data-fit>${value}</dd></div>`;

function Details({ w, u, d }) {
  const slow = hooks.useMemo(() => {
    const hot = hotOnes(d.alerts),
      full = fullOnes(d.alerts);
    return html`
      ${d.volumes.length > 0 && html`<ul class="nas-volumes-list nas-card">${d.volumes.map((v) => html`<${Volume} key=${v.id} v=${v} base=${u.base} full=${full.has(v.name)} />`)}</ul>`}
      ${
        d.disks.length > 0 &&
        html`
        <ul class="nas-table nas-card">
          ${d.disks.map(
            (x, i) => html`
            <li key=${i} class=${`is-${diskTone(x, hot)}`}>
              <i class="nas-led" /><span class="nas-table-name">${x.name}<small>${[x.model, size(x.size), x.volume].filter(Boolean).join(", ")}</small></span>
              <span>${x.state === "ok" ? "" : t(`nas.disk_${x.state}`)}</span><b>${deg(x.temp)}</b>
            </li>`
          )}
        </ul>`
      }
      ${
        d.apps.length > 0 &&
        html`
        <div class="nas-card">
          <h4>${t("nas.apps_running", { n: d.apps.filter((a) => a.state === "up").length, total: d.apps.length })}</h4>
          <ul class="nas-apps">${d.apps.map((a, i) => html`<li key=${i} class=${`is-${a.state}`}><i class="nas-led" />${a.name}</li>`)}</ul>
        </div>`
      }`;
  }, [d, u.base]);
  return html`
    <section class=${`nas-detail is-${tone(u)}`}>
      <h3 class="nas-detail-name"><i class="nas-led" />${u.name}</h3>
      <p class="sheet-sub nas-detail-sub">${[...new Set([BRAND[u.type], u.model, u.version, u.boot ? t("nas.up_for", { time: uptime(u.boot) }) : ""])].filter((x) => x && x !== u.name).join(", ")}</p>
      ${
        !u.online
          ? html`<p class="nas-alert">${loading(u) ? t("nas.looking") : why(u)}</p>`
          : d.alerts.length
            ? d.alerts.map((a, i) => html`<p key=${i} class=${`nas-alert is-${a.level}`}>${alertText(a)}</p>`)
            : html`<p class="nas-alert">${t("nas.all_good")}</p>`
      }
      ${
        u.online &&
        html`
        <dl class="nas-facts nas-card">
          <${Fact} label=${t("nas.cpu")} value=${pct(u.cpu)} /><${Fact} label=${t("nas.memory")} value=${pct(u.mem)} />
          <${Fact} label=${t("nas.temperature")} value=${deg(u.temp)} /><${Fact} label=${t("nas.down")} value=${rate(u.down)} /><${Fact} label=${t("nas.up")} value=${rate(u.up)} />
        </dl>`
      }
      ${slow}
      ${u.online && u.type !== "unraid" && html`<div class="nas-actions"><${Power} w=${w} u=${u} what="restart" icon="refresh" /><${Power} w=${w} u=${u} what="shutdown" icon="power" /></div>`}
    </section>`;
}

function Sheet({ w }) {
  const { units, data } = useUnits(w);
  return html`<div class="sheet-body nas-sheet"><h2 class="sheet-title">${t("nas.name")}</h2><div class="nas-details">${units.map((u) => html`<${Details} key=${u.slot} w=${w} u=${u} d=${data(u)} />`)}</div></div>`;
}

registerWidget("nas.overview", Overview);
registerWidget("nas.volumes", Volumes);
registerWidget("nas.disks", Disks);
