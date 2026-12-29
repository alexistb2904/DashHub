const { html, hooks, live: state = window.DashHub.state, editing, registerWidget, Icon, run, t } = window.DashHub;

const APPS = { powerpoint: "presentation.powerpoint", google: "presentation.google_slides", pdf: "presentation.pdf" };

function clock(seconds) {
  const s = Math.max(0, Math.ceil(seconds));
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
}

function useTick(on) {
  const [, setNow] = hooks.useState(0);
  hooks.useEffect(() => {
    if (!on) return;
    const id = setInterval(() => setNow(Date.now()), 250);
    return () => clearInterval(id);
  }, [on]);
}

function Remote({ w }) {
  const p = state.value.presentation ?? { timer: {} };
  const timer = p.timer ?? {};
  useTick(Boolean(timer.ends));
  const left = timer.ends ? (timer.ends - Date.now()) / 1000 : (timer.left ?? (w.minutes ?? 20) * 60);
  const go = (what, params) => !editing.value && run(w, what, params);
  const key = ({ icon, label, what, on, wide }) => html`
    <button class=${`pr-key${on ? " on" : ""}${wide ? " wide" : ""}`} aria-pressed=${on === undefined ? null : on} aria-label=${label}
      onClick=${() => go(what)}><${Icon} name=${icon} size=${26} /></button>`;
  return html`
    <div class="pr">
      <div class="pr-head">
        <span class="pr-slide" data-fit="0.8">
          ${p.slide ? t("presentation.slide_n_of_total", { n: p.slide, total: p.slides }) : t("presentation.slide_show")}
          ${APPS[p.app] && html`<span class="pr-app">${t(APPS[p.app])}</span>`}
        </span>
        <button class=${`pr-timer${timer.over ? " over" : timer.ends ? " running" : ""}`}
          aria-label=${t(timer.ends ? "presentation.pause_the_timer" : "presentation.start_the_timer")}
          onClick=${() => go("presentation.timer", { minutes: w.minutes ?? 20 })}>
          <${Icon} name="timer" size=${18} />${timer.over ? t("presentation.times_up") : clock(left)}
        </button>
        ${
          timer.total &&
          html`<button class="pr-reset" aria-label=${t("presentation.reset_the_timer")} onClick=${() => go("presentation.stop_timer")}>
          <${Icon} name="refresh" size=${18} /></button>`
        }
      </div>
      ${p.notes && html`<p class="pr-notes">${p.notes}</p>`}
      <div class="pr-keys">
        ${key({ icon: "prev", label: t("presentation.previous_slide"), what: "presentation.previous" })}
        ${p.can_black && key({ icon: "eye-off", label: t("presentation.black_screen"), what: "presentation.black", on: p.black })}
        ${key({ icon: "next", label: t("presentation.next_slide"), what: "presentation.next", wide: true })}
      </div>
    </div>`;
}

registerWidget("presentation.remote", Remote);
