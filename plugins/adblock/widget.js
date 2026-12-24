const { html, hooks, live: state = window.DashHub.state, registerWidget, run, Empty, Icon, t, locale, now, editing } = window.DashHub;

function useTick(ms) {
  const [, setTick] = hooks.useState(0);
  hooks.useEffect(() => {
    const id = setInterval(() => setTick((n) => n + 1), ms);
    return () => clearInterval(id);
  }, [ms]);
}

const number = (n, digits = 0) => n.toLocaleString(locale(), { maximumFractionDigits: digits });

function Stats({ w }) {
  useTick(15000);
  const s = state.value.adblock;
  if (!s) return html`<${Empty} icon="shield" title=${t("adblock.adblock_is_off")} hint=${t("adblock.turn_it_on")} />`;
  if (!s.connected) return html`<${Empty} icon="shield" title=${t("adblock.not_connected")} hint=${t("adblock.see_extensions")} />`;
  const minutes = Math.max(1, Number(w.minutes) || 5);
  const left = s.until ? Math.max(1, Math.round((s.until - now()) / 60)) : null;
  const press = () => !editing.value && run(w, "adblock.pause", { minutes });
  const label = s.paused ? t("adblock.resume") : t("adblock.pause_for", { n: minutes });
  return html`
    <div class=${`adblock${s.paused ? " is-paused" : ""}`}>
      <div class="adblock-head">
        <span class="adblock-led" aria-hidden="true"></span>
        <span class="adblock-name">${t(s.kind === "adguard" ? "adblock.adguard" : "adblock.pihole")}</span>
      </div>
      <div class="adblock-main">
        <span class="adblock-big" data-fit>${s.paused ? t("adblock.paused") : `${number(s.percent, 1)} %`}</span>
        <span class="adblock-small">${s.paused
          ? (left ? t("adblock.back_in", { n: left }) : t("adblock.off_until_resumed"))
          : t("adblock.blocked_of", { blocked: number(s.blocked), total: number(s.total) })}</span>
      </div>
      <button class="adblock-button" aria-label=${label} onClick=${press}>
        <${Icon} name=${s.paused ? "play" : "pause"} size=${18} />
        <span>${label}</span>
      </button>
    </div>`;
}

registerWidget("adblock.stats", Stats);
