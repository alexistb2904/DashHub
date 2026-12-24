const { html, hooks, live: state = window.DashHub.state, editing, registerWidget, run, Icon, Empty, t, locale, now } = window.DashHub;

const UNITS = [["year", 31536000], ["month", 2592000], ["week", 604800], ["day", 86400], ["hour", 3600], ["minute", 60]];

function ago(time) {
  if (!time) return "";
  const gap = Math.min(0, time - now());
  const [unit, size] = UNITS.find(([, size]) => -gap >= size) ?? ["minute", 60];
  return new Intl.RelativeTimeFormat(locale(), { numeric: "auto", style: "short" }).format(Math.round(gap / size), unit);
}

function useTick(ms) {
  const [, set] = hooks.useState(0);
  hooks.useEffect(() => {
    const id = setInterval(() => set((n) => n + 1), ms);
    return () => clearInterval(id);
  }, [ms]);
}

function Headlines({ w }) {
  useTick(60000);
  const s = state.value.rss;
  if (!s) return html`<${Empty} icon="bookmark" title=${t("rss.headlines")} hint=${t("rss.turn_it_on")} />`;
  const rows = (w.feed ? s.by_feed?.[w.feed] : s.items) ?? [];
  if (!rows.length) return html`<${Empty} icon="bookmark" title=${t("rss.no_headlines")} hint=${t(s.errors ? "rss.no_headlines_errors" : "rss.no_headlines_hint")} />`;
  const title = w.feed ? rows[0].source : t("rss.headlines");
  return html`
    <div class="rss">
      <span class="rss-head"><${Icon} name="bookmark" size=${18} /><span data-fit="0.8">${title}</span></span>
      <ul class="rss-list" data-noswipe>
        ${rows.map((r) => {
          const meta = [w.source !== false && !w.feed && r.source, ago(r.time)].filter(Boolean).join(" · ");
          return html`
            <li key=${r.id}>
              <button class="rss-item" disabled=${!r.link} aria-label=${r.link ? t("rss.open_headline", { title: r.title }) : r.title}
                onClick=${() => r.link && !editing.value && run(w, "rss.open", { id: r.id })}>
                <span class="rss-title">${r.title}</span>
                ${meta && html`<span class="rss-meta">${meta}</span>`}
              </button>
            </li>`;
        })}
      </ul>
    </div>`;
}

registerWidget("rss.list", Headlines);
