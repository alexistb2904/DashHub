const { html, live: state = window.DashHub.state, registerWidget, run, Key, Empty, openSheet, t } = window.DashHub;

const mood = (s) => (s.up === false ? "down" : s.up ? "up" : "wait");

const count = (s) => (s.up ? `${s.players}/${s.max}` : s.up === false ? t("gameservers.offline") : t("gameservers.checking"));

function statusFor(w) {
  const all = state.value.gameservers;
  if (!all || !w.server) return all;
  const servers = all.servers.filter((s) => s.id === w.server);
  return { ...all, servers, total: servers.length, online: servers.filter((s) => s.up).length, players: servers.reduce((n, s) => n + (s.players ?? 0), 0) };
}

function Row({ s }) {
  return html`
    <li class=${`gameservers-row is-${mood(s)}`}>
      <span class="gameservers-dot" aria-hidden="true"></span>
      <span class="gameservers-name">${s.name}</span>
      <span class="gameservers-count">${count(s)}</span>
    </li>`;
}

function Status({ w }) {
  const s = statusFor(w);
  if (!s) return html`<${Empty} icon="gamepad" title=${t("gameservers.checks_are_off")} hint=${t("gameservers.turn_it_on")} />`;
  if (!s.total) return html`<${Empty} icon="gamepad" title=${t("gameservers.no_server_yet")} hint=${t("gameservers.add_servers_hint")} />`;
  const down = s.total - s.online;
  const label = t("gameservers.summary", { players: s.players, online: s.online, total: s.total });
  return html`
    <${Key} class=${`gameservers${down && !s.online ? " is-bad" : ""}`} label=${label}
      onPress=${() => openSheet(Sheet, { w })} onHold=${() => run(w, "gameservers.check")}>
      <div class="gameservers-in">
        <div class="gameservers-head">
          <span class="gameservers-big" data-fit>${s.players}</span>
          <span class="gameservers-small" data-fit>${t("gameservers.players")}</span>
        </div>
        <ul class="gameservers-list">${s.servers.map((x) => html`<${Row} key=${x.id} s=${x} />`)}</ul>
      </div>
    <//>`;
}

function Sheet({ w }) {
  const s = statusFor(w);
  const servers = s?.servers ?? [];
  return html`
    <div class="sheet-body gameservers-sheet">
      <div class="gameservers-sheet-head">
        <div>
          <h2 class="sheet-title">${t("gameservers.name")}</h2>
          <p class="sheet-sub">${s ? t("gameservers.summary", { players: s.players, online: s.online, total: s.total }) : ""}</p>
        </div>
        <${Key} class="gameservers-refresh" label=${t("gameservers.check_now")} onPress=${() => run(w, "gameservers.check")}>
          ${t("gameservers.check_now")}
        <//>
      </div>
      <ul class="gameservers-cards">
        ${servers.map(
          (x) => html`
          <li key=${x.id} class=${`gameservers-card is-${mood(x)}`}>
            <div class="gameservers-card-top">
              <span class="gameservers-dot" aria-hidden="true"></span>
              <span class="gameservers-name">${x.name}</span>
              <span class="gameservers-count">${count(x)}</span>
            </div>
            ${x.motd && html`<p class="gameservers-motd">${x.motd}</p>`}
            <p class="gameservers-facts">
              <span>${x.address}</span>
              ${x.map && html`<span>${t("gameservers.map", { map: x.map })}</span>`}
              ${x.game_name && html`<span>${x.game_name}</span>`}
              ${x.version && html`<span>${x.version}</span>`}
              ${x.bots ? html`<span>${t("gameservers.bots", { n: x.bots })}</span>` : null}
              ${x.ms != null && html`<span>${t("gameservers.ms", { n: x.ms })}</span>`}
            </p>
            ${x.sample?.length ? html`<p class="gameservers-facts">${x.sample.join(", ")}</p>` : null}
            ${x.reason && html`<p class="gameservers-reason">${x.reason}</p>`}
          </li>`
        )}
      </ul>
    </div>`;
}

registerWidget("gameservers.status", Status);
