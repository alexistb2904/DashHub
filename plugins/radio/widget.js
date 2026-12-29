const { html, hooks, live: state = window.DashHub.state, editing, registerWidget, run, guess, Key, Icon, Empty, TextField, openSheet, t } = window.DashHub;

const meta = (s) => [s.country, [s.codec, s.bitrate ? t("radio.kbps", { n: s.bitrate }) : ""].filter(Boolean).join(" ")].filter(Boolean).join(" · ");

function Logo({ s }) {
  const [broken, setBroken] = hooks.useState(false);
  if (!s?.favicon?.startsWith("https://") || broken) return html`<span class="radio-logo"><${Icon} name="broadcast" size=${18} /></span>`;
  return html`<span class="radio-logo"><img src=${s.favicon} alt="" loading="lazy" referrerpolicy="no-referrer" onError=${() => setBroken(true)} /></span>`;
}

const toggle = (w, s) => !editing.value && run(w, "radio.play", { station: s.id });

function Row({ w, s, playing }) {
  return html`
    <li>
      <${Key} class="radio-row" label=${s.name} active=${playing} onPress=${() => toggle(w, s)}>
        <${Logo} s=${s} />
        <span class="radio-text"><span class="radio-name" data-fit="0.8">${s.name}</span><span class="radio-sub" data-fit="0.8">${meta(s)}</span></span>
        ${playing && html`<${Icon} name="stop" size=${18} />`}
      <//>
    </li>`;
}

function Found({ w, s, playing, favorite }) {
  const star = () => {
    if (editing.value) return;
    const sent = run(w, "radio.favorite", { station: s.id });
    const all = state.value.radio?.favorites ?? [];
    guess(["radio", "favorites"], favorite ? all.filter((f) => f.id !== s.id) : [...all, s], sent);
  };
  return html`
    <li class=${`radio-found${playing ? " on" : ""}`}>
      <button class="radio-hit" aria-pressed=${playing} onClick=${() => toggle(w, s)}>
        <${Logo} s=${s} />
        <span class="radio-text"><span class="radio-name" data-fit="0.8">${s.name}</span><span class="radio-sub" data-fit="0.8">${meta(s)}</span></span>
      </button>
      <button class=${`radio-star${favorite ? " on" : ""}`} aria-pressed=${favorite} onClick=${star}
        aria-label=${t(favorite ? "radio.remove_from_favorites" : "radio.add_to_favorites")}>
        <${Icon} name="star" size=${20} />
      </button>
    </li>`;
}

function SearchSheet({ w }) {
  const [q, setQ] = hooks.useState("");
  const [found, setFound] = hooks.useState(null);
  const [error, setError] = hooks.useState(null);
  hooks.useEffect(() => {
    const stop = new AbortController();
    const wait = setTimeout(() => {
      fetch(`/p/radio/stations?${new URLSearchParams({ q: q.trim() })}`, { signal: stop.signal })
        .then(async (r) => (r.ok ? r.json() : Promise.reject(new Error((await r.text()) || t("radio.directory_unreachable")))))
        .then(
          (list) => (setError(null), setFound(list)),
          (e) => e.name !== "AbortError" && setError(e.message)
        );
    }, 400);
    return () => (clearTimeout(wait), stop.abort());
  }, [q]);
  const s = state.value.radio ?? {};
  const mine = new Set((s.favorites ?? []).map((f) => f.id));
  const now = s.station?.id;
  return html`
    <div class="sheet-body radio-sheet">
      <h2 class="sheet-title">${t("radio.search_stations")}</h2>
      <div class="radio-field"><${Icon} name="search" size=${20} />
        <${TextField} value=${q} onInput=${setQ} label=${t("radio.search")} placeholder=${t("radio.search_placeholder")} /></div>
      ${
        error
          ? html`<${Empty} icon="alert" title=${error} />`
          : !found
            ? html`<div class="radio-wait" aria-busy="true">${t("radio.searching")}</div>`
            : !found.length
              ? html`<${Empty} icon="search" title=${t("radio.no_result")} />`
              : html`<ul class="radio-list radio-results" data-noswipe>
            ${found.map((x) => html`<${Found} key=${x.id} w=${w} s=${x} playing=${x.id === now} favorite=${mine.has(x.id)} />`)}
          </ul>`
      }
    </div>`;
}

function Stations({ w }) {
  const s = state.value.radio;
  if (!s) return html`<${Empty} icon="broadcast" title=${t("radio.name")} hint=${t("radio.turn_it_on")} />`;
  const favorites = s.favorites ?? [];
  const now = s.station;
  const search = html`
    <${Key} class="radio-search" label=${t("radio.search_stations")} onPress=${() => !editing.value && openSheet(SearchSheet, { w })}>
      <${Icon} name="search" size=${22} />
    <//>`;
  return html`
    <div class="radio">
      <div class=${`radio-now${now ? " on" : ""}`}>
        <${Logo} s=${now} />
        <span class="radio-text">
          <span class="radio-name" data-fit="0.8">${now ? now.name : t("radio.nothing_playing")}</span>
          ${now && html`<span class="radio-sub" data-fit="0.8">${s.title || meta(now)}</span>`}
        </span>
        ${
          now &&
          html`<${Key} class="radio-stop" label=${t("radio.stop")} onPress=${() => !editing.value && run(w, "radio.stop")}>
          <${Icon} name="stop" size=${20} /><//>`
        }
      </div>
      ${
        favorites.length
          ? html`<ul class="radio-list" data-noswipe>
            ${favorites.map((x) => html`<${Row} key=${x.id} w=${w} s=${x} playing=${x.id === now?.id} />`)}
          </ul>`
          : html`<${Empty} icon="star" title=${t("radio.no_favorites")} hint=${t("radio.no_favorites_hint")} />`
      }
      ${search}
    </div>`;
}

registerWidget("radio.stations", Stations);
