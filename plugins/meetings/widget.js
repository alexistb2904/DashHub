const { html, live: state = window.DashHub.state, editing, registerWidget, Icon, run, t } = window.DashHub;

const APPS = { teams: "meetings.teams", zoom: "meetings.zoom", meet: "meetings.meet" };

function Controls({ w }) {
  const m = state.value.meetings ?? {};
  const app = w.app && w.app !== "auto" ? w.app : m.app;
  const go = (what) => !editing.value && run(w, what, { app: w.app || "auto" });
  const key = ({ on, icon, label, what }) => html`
    <button class=${`mt-key${on ? " on" : ""}`} aria-pressed=${on === undefined ? null : on} onClick=${() => go(what)}>
      <${Icon} name=${icon} size=${26} /><span data-fit="0.8">${label}</span>
    </button>`;
  return html`
    <div class="mt">
      <div class="mt-head">
        <span class=${`mt-dot${m.in_call ? " live" : ""}`} aria-hidden="true"></span>
        <span class="mt-name" data-fit="0.8">${m.in_call && app ? t(APPS[app]) : t("meetings.not_in_a_call")}</span>
      </div>
      <div class="mt-keys">
        ${key({ icon: "mic", label: t("meetings.mute_short"), what: "meetings.mute" })}
        ${key({ on: Boolean(m.camera), icon: "webcam", label: t("meetings.camera_short"), what: "meetings.camera" })}
        ${key({ icon: "user", label: t("meetings.hand_short"), what: "meetings.hand" })}
        ${app !== "meet" && key({ icon: "phone-off", label: t("meetings.leave_short"), what: "meetings.leave" })}
      </div>
    </div>`;
}

registerWidget("meetings.controls", Controls);
