const { html, state, registerWidget, run, Icon, Empty, openSheet, closeSheet, t, locale, editing } = window.DashHub;

const steam = () => state.value.steam;
const cover = (id) => `/p/steam/cover?id=${encodeURIComponent(id)}`;
const day = (ts) => new Date(ts * 1000).toLocaleDateString(locale(), { day: "numeric", month: "short", year: "numeric" });

function Cover({ game, cls }) {
  return html`
    <span class=${`steam-cover ${cls ?? ""}`} aria-hidden="true">
      <span class="steam-cover-name">${game.name}</span>
      <img src=${cover(game.id)} alt="" loading="lazy" decoding="async" onError=${(e) => e.currentTarget.remove()} />
    </span>`;
}

const launch = (w, game) => !editing.value && run(w, "steam.launch", { game: game.id });

function GameSheet({ w, id, close }) {
  const s = steam() ?? {};
  const game = (state.value.steam_library ?? []).find((g) => g.id === id);
  if (!game) return html`<div class="sheet-body"><h2 class="sheet-title">${t("steam.no_longer_installed")}</h2></div>`;
  const running = s.running_id === game.id;
  const facts = [
    game.last ? t("steam.last_played_on", { date: day(game.last) }) : t("steam.never_played"),
    game.size ? t("steam.n_gb", { n: game.size.toLocaleString(locale()) }) : null,
    game.state !== "ready" ? t(`steam.game_${game.state}`) + (game.progress != null ? ` · ${Math.round(game.progress * 100)}%` : "") : null,
  ].filter(Boolean);
  return html`
    <div class="sheet-body steam-game">
      <${Cover} game=${game} cls="steam-game-cover" />
      <div class="steam-game-text">
        <h2 class="sheet-title">${game.name}</h2>
        <ul class="steam-facts">${facts.map((f) => html`<li key=${f}>${f}</li>`)}</ul>
        ${running
          ? html`<p class="steam-now"><${Icon} name="gamepad" size=${22} />${t("steam.playing_now")}</p>`
          : html`<button class="steam-play" onClick=${() => { launch(w, game); (close ?? closeSheet)(); }}>
              <${Icon} name="play" size=${26} />${t("steam.play")}
            </button>`}
      </div>
    </div>`;
}

function Library({ w }) {
  const s = steam();
  if (!s) return html`<${Empty} icon="gamepad" title=${t("steam.steam_is_off")} hint=${t("steam.turn_it_on_in_extensions")} />`;
  if (!s.found) return html`<${Empty} icon="gamepad" title=${t("steam.no_steam_here")} hint=${t("steam.see_extensions")} />`;
  const picked = new Set((w.games ?? []).map((g) => String(g.value ?? g)));
  const games = (state.value.steam_library ?? []).filter((g) => !picked.size || picked.has(String(g.id)))
    .slice(0, Math.max(1, Number(w.count) || 12));
  if (!games.length) return html`<${Empty} icon="gamepad" title=${t("steam.no_games_installed")} />`;
  const tap = (g) => {
    if (editing.value || w.tap === "none") return;
    if (w.tap === "launch") launch(w, g);
    else openSheet(GameSheet, { w, id: g.id });
  };
  return html`
    <div class=${`steam-grid${w.names ? " names" : ""}`} role="group" aria-label=${t("steam.library")}>
      ${games.map((g) => html`
        <button key=${g.id} class=${`steam-card${s.running_id === g.id ? " on" : ""}`} aria-label=${g.name}
          aria-disabled=${w.tap === "none"} onClick=${() => tap(g)}>
          <${Cover} game=${g} />
          ${g.state !== "ready" && html`
            <span class="steam-badge" title=${t(`steam.game_${g.state}`)}><${Icon} name="download" size=${14} /></span>
            ${g.progress != null && html`<span class="steam-bar"><i style=${{ width: `${g.progress * 100}%` }} /></span>`}`}
          ${w.names && html`<span class="steam-card-name">${g.name}</span>`}
        </button>`)}
    </div>`;
}

function Avatar({ f }) {
  return html`
    <span class=${`steam-avatar ${f.state}`} aria-hidden="true">
      <span>${(f.name || "?").slice(0, 1).toUpperCase()}</span>
      ${f.avatar && html`<img src=${`/p/steam/avatar?id=${f.id}`} alt="" loading="lazy" onError=${(e) => e.currentTarget.remove()} />`}
    </span>`;
}

function Friends({ w }) {
  const s = steam();
  if (!s) return html`<${Empty} icon="group" title=${t("steam.steam_is_off")} hint=${t("steam.turn_it_on_in_extensions")} />`;
  if (!s.api) return html`<${Empty} icon="group" title=${t("steam.friends_need_a_key")} hint=${t("steam.see_extensions")} />`;
  if (!s.connected) return html`<${Empty} icon="group" title=${t("steam.friends_unavailable")} hint=${t("steam.see_extensions")} />`;
  const all = state.value.steam_friends ?? [];
  const shown = w.offline ? all : all.filter((f) => f.state !== "offline");
  if (!shown.length) return html`<${Empty} icon="group" title=${t("steam.no_friends_online")} />`;
  return html`
    <div class="steam-friends">
      <h3 class="steam-friends-title">${t("steam.n_online", { n: s.friends_online })}</h3>
      <ul>
        ${shown.map((f) => html`
          <li key=${f.id} class=${`steam-friend ${f.state}`}>
            <${Avatar} f=${f} />
            <span class="steam-friend-text">
              <b>${f.name}</b>
              <small>${f.game ?? t(`steam.state_${f.state}`)}</small>
            </span>
          </li>`)}
      </ul>
    </div>`;
}

registerWidget("steam.library", Library);
registerWidget("steam.friends", Friends);
