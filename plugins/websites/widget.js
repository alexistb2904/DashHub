const { html, hooks, state, registerWidget, run, Key, Empty, Icon, openSheet, t, now } = window.DashHub;

const CERT_WARN_DAYS = 14;

function useTick(ms) {
  const [, setTick] = hooks.useState(0);
  hooks.useEffect(() => {
    const id = setInterval(() => setTick((n) => n + 1), ms);
    return () => clearInterval(id);
  }, [ms]);
}

function span(seconds) {
  const s = Math.max(1, Math.round(seconds));
  if (s < 90) return t("websites.n_seconds", { n: s });
  if (s < 5400) return t("websites.n_minutes", { n: Math.round(s / 60) });
  if (s < 172800) return t("websites.n_hours", { n: Math.round(s / 3600) });
  return t("websites.n_days", { n: Math.round(s / 86400) });
}

const mood = (site) => (site.up === false ? "down" : site.failing ? "shaky" : site.up ? "up" : "wait");

function Spark({ history }) {
  const points = history ?? [];
  if (points.length < 2) return html`<svg class="websites-spark" viewBox="0 0 60 16" aria-hidden="true"></svg>`;
  const values = points.filter((v) => v != null);
  const top = Math.max(...values, 1);
  const step = 60 / (points.length - 1);
  let path = "";
  let pen = false;
  const ticks = [];
  points.forEach((v, i) => {
    const x = (i * step).toFixed(1);
    if (v == null) {
      pen = false;
      ticks.push(x);
      return;
    }
    const y = (14 - (v / top) * 12).toFixed(1);
    path += `${pen ? "L" : "M"}${x} ${y}`;
    pen = true;
  });
  return html`<svg class="websites-spark" viewBox="0 0 60 16" preserveAspectRatio="none" aria-hidden="true">
    <path d=${path} />
    ${ticks.map((x) => html`<rect key=${x} class="websites-tick" x=${Number(x) - 0.75} y="13" width="1.5" height="3" />`)}
  </svg>`;
}

function rowNote(site) {
  if (site.up === false) return site.since ? t("websites.down_for", { time: span(now() - site.since) }) : t("websites.down");
  if (site.ms != null) return t("websites.ms", { n: site.ms });
  if (site.failing) return t("websites.retrying");
  return t("websites.waiting");
}

function Row({ site, graph }) {
  const kind = mood(site);
  const cert = site.cert_days != null && site.cert_days < CERT_WARN_DAYS;
  return html`
    <li class=${`websites-row is-${kind}`}>
      <span class="websites-dot" aria-hidden="true"></span>
      <span class="websites-name" data-fit="0.8">${site.name}</span>
      ${cert && html`<span class="websites-cert">${t("websites.cert_short", { n: site.cert_days })}</span>`}
      ${graph && html`<${Spark} history=${site.history} />`}
      <span class="websites-ms">${rowNote(site)}</span>
    </li>`;
}

function headline(s) {
  const down = s.sites.filter((x) => x.up === false);
  if (down.length === 1) return { bad: true, big: down[0].name, small: t("websites.is_down_short") };
  if (down.length > 1) return { bad: true, big: `${down.length}`, small: t("websites.sites_down") };
  return { bad: false, big: `${s.up}/${s.total}`, small: t("websites.up") };
}

function statusFor(w) {
  const stateOfSites = state.value.websites;
  if (!stateOfSites || !w.site) return stateOfSites;
  const sites = stateOfSites.sites.filter((s) => s.id === w.site);
  return { ...stateOfSites, sites, total: sites.length, up: sites.filter((s) => s.up === true).length };
}

function Status({ w }) {
  useTick(30000);
  const s = statusFor(w);
  if (!s) return html`<${Empty} icon="globe" title=${t("websites.monitor_is_off")} hint=${t("websites.turn_it_on")} />`;
  if (!s.total) return html`<${Empty} icon="globe" title=${t("websites.no_site_yet")} hint=${t("websites.add_sites_hint")} />`;
  const head = headline(s);
  const rows = w.only_down ? s.sites.filter((x) => x.up === false || x.failing) : s.sites;
  const label = head.bad ? t("websites.summary_down", { what: `${head.big} ${head.small}` }) : t("websites.summary_up", { up: s.up, total: s.total });
  return html`
    <${Key} class=${`websites${head.bad ? " is-bad" : ""}`} label=${label}
      onPress=${() => openSheet(Sheet, { w })} onHold=${() => run(w, "websites.check")}>
      <div class="websites-in">
        <div class="websites-head">
          <span class="websites-led" aria-hidden="true"></span>
          <span class="websites-big" data-fit>${head.big}</span>
          <span class="websites-small" data-fit="0.8">${head.small}</span>
        </div>
        ${
          rows.length
            ? html`<ul class="websites-list">${rows.map((site) => html`<${Row} key=${site.name} site=${site} graph=${w.graph !== false} />`)}</ul>`
            : html`<p class="websites-calm"><${Icon} name="check" size=${16} />${t("websites.all_sites_up")}</p>`
        }
      </div>
    <//>`;
}

function Sheet({ w }) {
  useTick(10000);
  const s = statusFor(w);
  const sites = s?.sites ?? [];
  return html`
    <div class="sheet-body websites-sheet">
      <div class="websites-sheet-head">
        <div>
          <h2 class="sheet-title">${t("websites.name")}</h2>
          <p class="sheet-sub">${s ? t("websites.summary_up", { up: s.up, total: s.total }) : ""}
            ${s?.checked ? ` · ${t("websites.checked_ago", { time: span(now() - s.checked) })}` : ""}</p>
        </div>
        <${Key} class="websites-refresh" label=${t("websites.check_now")} onPress=${() => run(w, "websites.check")}>
          <${Icon} name="refresh" size=${20} /><span>${t("websites.check_now")}</span>
        <//>
      </div>
      <ul class="websites-cards">
        ${sites.map((site) => {
          const good = (site.history ?? []).filter((v) => v != null).length;
          const total = (site.history ?? []).length;
          return html`
            <li key=${site.name} class=${`websites-card is-${mood(site)}`}>
              <div class="websites-card-top">
                <span class="websites-dot" aria-hidden="true"></span>
                <span class="websites-name" data-fit="0.8">${site.name}</span>
                <span class="websites-ms">${rowNote(site)}</span>
              </div>
              <${Spark} history=${site.history} />
              <p class="websites-facts">
                <span>${site.host}</span>
                ${site.status != null && html`<span>${t("websites.http_status", { status: site.status })}</span>`}
                ${total > 0 && html`<span>${t("websites.checks_ok", { good, total })}</span>`}
                ${
                  site.cert_days != null &&
                  html`<span class=${site.cert_days < CERT_WARN_DAYS ? "websites-warn" : ""}>
                  ${t("websites.cert_days", { n: site.cert_days })}</span>`
                }
                ${site.up !== false && site.since && html`<span>${t("websites.up_for", { time: span(now() - site.since) })}</span>`}
              </p>
              ${site.reason && html`<p class="websites-reason">${site.reason}</p>`}
            </li>`;
        })}
      </ul>
    </div>`;
}

registerWidget("websites.status", Status);
