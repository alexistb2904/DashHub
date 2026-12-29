const { html, hooks, live: state = window.DashHub.state, registerWidget, run, Key, Empty, Bar, openSheet, t } = window.DashHub;

const STATES = {
  installed: "gamestate.state_installed",
  ready: "gamestate.state_ready",
  outdated: "gamestate.state_outdated",
  taken: "gamestate.state_taken",
  missing: "gamestate.state_missing",
};

const clock = (s) => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;

function moment(g) {
  if (g.alive === false) return g.respawn > 0 ? t("gamestate.respawn_in", { n: Math.ceil(g.respawn) }) : t("gamestate.dead");
  if (g.game === "cs2") return g.round != null ? t("gamestate.round", { n: g.round + 1 }) : "";
  return g.clock != null ? clock(Math.max(0, g.clock)) : "";
}

function second(g) {
  if (g.game === "cs2" && g.armor != null) return { label: t("gamestate.armor"), value: g.armor, max: 100 };
  if (g.mana_max) return { label: t("gamestate.mana"), value: Math.round(g.mana), max: g.mana_max };
  return null;
}

function Hud({ w }) {
  const g = state.value.gamestate;
  const setup = () => openSheet(Setup, { w });
  if (!g?.game) {
    return html`<${Key} class="gamestate is-idle" label=${t("gamestate.set_up")} onPress=${setup}>
      <${Empty} icon="gamepad" title=${t("gamestate.no_game")} hint=${t("gamestate.no_game_hint")} />
    <//>`;
  }
  const other = second(g);
  const cash = g.game === "cs2" ? g.money : g.gold;
  return html`
    <${Key} class=${`gamestate${g.alive === false ? " is-dead" : ""}`} label=${t("gamestate.hud_label", { name: g.character || g.title })} onPress=${setup}>
      <div class="gamestate-in">
        <div class="gamestate-head">
          <span class="gamestate-name">${g.character || g.title}</span>
          <span class="gamestate-moment">${moment(g)}</span>
        </div>
        ${
          g.health != null &&
          html`<div class=${`gamestate-bars${g.health_percent <= 25 ? " is-low" : ""}`}>
          <${Bar} label=${t("gamestate.health")} text=${String(g.health)} ratio=${g.health_max ? g.health / g.health_max : 0} alert=${2} />
          ${other && html`<${Bar} label=${other.label} text=${String(other.value)} ratio=${other.value / other.max} alert=${2} />`}
        </div>`
        }
        <div class="gamestate-foot">
          ${g.kda && html`<span>${t("gamestate.kda_short", { kda: g.kda })}</span>`}
          ${cash != null && html`<span>${t(g.game === "cs2" ? "gamestate.money_short" : "gamestate.gold_short", { n: cash })}</span>`}
        </div>
      </div>
    <//>`;
}

function Setup({ w }) {
  const [games, setGames] = hooks.useState(undefined);
  const load = () =>
    fetch("/p/gamestate/setup")
      .then((r) => (r.ok ? r.json() : null))
      .then(setGames, () => setGames(null));
  hooks.useEffect(() => {
    load();
  }, []);
  const install = async (game) => {
    await run(w, "gamestate.install", { game });
    load();
  };
  return html`
    <div class="sheet-body gamestate-sheet">
      <h2 class="sheet-title">${t("gamestate.setup_title")}</h2>
      <p class="sheet-sub">${t("gamestate.setup_intro")}</p>
      ${games === null && html`<p class="gamestate-note">${t("gamestate.open_on_pc")}</p>`}
      <ul class="gamestate-games">
        ${(games ?? []).map(
          (g) => html`
          <li key=${g.game} class=${`gamestate-game is-${g.state}`}>
            <div class="gamestate-game-top">
              <span class="gamestate-name">${g.label}</span>
              <span class="gamestate-state">${t(STATES[g.state])}</span>
              ${
                (g.state === "ready" || g.state === "outdated") &&
                html`
                <${Key} class="gamestate-install" label=${t(g.state === "ready" ? "gamestate.install" : "gamestate.update")} onPress=${() => install(g.game)}>
                  ${t(g.state === "ready" ? "gamestate.install" : "gamestate.update")}
                <//>`
              }
            </div>
            ${g.path && html`<p class="gamestate-path">${g.path}</p>`}
            ${g.game === "dota2" && html`<p class="gamestate-note">${t("gamestate.dota_launch_option")}</p>`}
            ${(g.state === "missing" || g.state === "taken") && html`<p class="gamestate-note">${t("gamestate.copy_by_hand")}</p>`}
            <details class="gamestate-details">
              <summary>${t("gamestate.show_config")}</summary>
              <pre class="gamestate-cfg">${g.text}</pre>
            </details>
          </li>`
        )}
        ${
          games !== undefined &&
          html`
          <li class="gamestate-game">
            <div class="gamestate-game-top">
              <span class="gamestate-name">${t("gamestate.lol")}</span>
              <span class="gamestate-state">${t("gamestate.state_nothing")}</span>
            </div>
            <p class="gamestate-note">${t("gamestate.lol_note")}</p>
          </li>`
        }
      </ul>
    </div>`;
}

registerWidget("gamestate.hud", Hud);
