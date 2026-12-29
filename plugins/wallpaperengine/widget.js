const { html, hooks, live: state = window.DashHub.state, editing, registerWidget, run, Key, Icon, Empty, TextField, openSheet, closeSheet, useCoverGrid, t } = window.DashHub;

const engine = () => state.value.wallpaperengine;
const thumb = (item) => `/p/wallpaperengine/thumb?${new URLSearchParams({ id: item.value, v: item.v })}`;
const Off = () => html`<${Empty} icon="image" title=${t("wallpaperengine.not_running")} hint=${t("wallpaperengine.not_running_hint")} />`;

const Name = ({ text }) => html`<span class="wpe-shade"><span class="wpe-name">${text}</span></span>`;

function Grid({ w, items, onPick }) {
  const [grid, fit] = useCoverGrid(items.length, { ratio: 1, min: 84, ideal: 128, cover: ".wpe-pic" });
  const on = engine()?.on ?? {};
  return html`
    <div class="wpe-grid" ref=${grid} style=${onPick ? undefined : fit}>
      ${items.map(
        (item) => html`
        <${Key} key=${item.value} class="wpe-pic" label=${item.label} active=${!!on[item.value]}
          onPress=${() => {
            if (editing.value) return;
            run(w, "wallpaperengine.set", { wallpaper: item.value, monitor: w.monitor ?? "" });
            onPick?.();
          }}>
          ${item.v ? html`<img src=${thumb(item)} alt="" loading="lazy" decoding="async" />` : html`<${Icon} name="image" size=${28} />`}
          <${Name} text=${item.label} />
          ${on[item.value] && html`<span class="wpe-on"><${Icon} name="check" size=${16} /></span>`}
        <//>`
      )}
    </div>`;
}

function useLibrary() {
  const [items, setItems] = hooks.useState(null);
  hooks.useEffect(() => {
    const stop = new AbortController();
    fetch("/p/wallpaperengine/library", { signal: stop.signal })
      .then((r) => (r.ok ? r.json() : []))
      .then(setItems, () => {});
    return () => stop.abort();
  }, [engine()?.running]);
  return items;
}

function Library({ w }) {
  const all = useLibrary();
  if (!engine() || !all) return null;
  const picked = (w.wallpapers ?? []).map((p) => p.value);
  const items = picked.length ? picked.map((id) => all.find((i) => i.value === id)).filter(Boolean) : all;
  if (!items.length) return html`<${Empty} icon="image" title=${t("wallpaperengine.no_wallpapers")} hint=${t("wallpaperengine.no_wallpapers_hint")} />`;
  return html`<${Grid} w=${w} items=${items} />`;
}

function Sheet({ w }) {
  const all = useLibrary();
  const [query, setQuery] = hooks.useState("");
  const words = query.trim().toLowerCase();
  const items = (all ?? []).filter((i) => i.label.toLowerCase().includes(words));
  return html`
    <div class="sheet-body">
      <h2 class="sheet-title">${t("wallpaperengine.library")}</h2>
      <div class="mu-field"><${Icon} name="search" size=${20} /><${TextField} value=${query} onInput=${setQuery} label=${t("wallpaperengine.search")} placeholder=${t("wallpaperengine.search")} /></div>
      <div class="wpe-sheet">
        ${all && !items.length ? html`<${Empty} icon="search" title=${t("wallpaperengine.no_wallpapers")} />` : html`<${Grid} w=${w} items=${items} onPick=${closeSheet} />`}
      </div>
    </div>`;
}

function Current({ w }) {
  const s = engine();
  if (!s) return null;
  if (!s.running) return html`<${Off} />`;
  const screen = s.screens.find((x) => (w.monitor ? x.monitor === w.monitor : x.wallpaper === s.wallpaper)) ?? s.screens[0];
  if (!screen?.wallpaper) return html`<${Empty} icon="image" title=${t("wallpaperengine.no_wallpaper_on")} />`;
  const tap = w.tap ?? "list";
  const press = () => {
    if (editing.value || tap === "none") return;
    if (tap === "random") run(w, "wallpaperengine.random", { monitor: w.monitor ?? "" });
    else openSheet(Sheet, { w });
  };
  return html`
    <${Key} class="wpe-current" label=${screen.title} onPress=${press}>
      <img key=${screen.v} src=${`/p/wallpaperengine/shot?${new URLSearchParams({ monitor: screen.monitor, v: screen.v })}`} alt="" decoding="async" />
      ${(w.title ?? true) && html`<${Name} text=${screen.title} />`}
    <//>`;
}

registerWidget("wallpaperengine.current", Current);
registerWidget("wallpaperengine.library", Library);
