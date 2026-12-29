const { html, live: state = window.DashHub.state, registerWidget, t, Feed } = window.DashHub;

function Events() {
  const s = state.value;
  const empty = s.streamerbot?.connected
    ? { icon: "bell", title: t("streamerbot.no_events_yet"), hint: t("streamerbot.events_show_up_here") }
    : { icon: "bell", title: t("streamerbot.not_connected"), hint: t("streamerbot.turn_on_its_websocket_server") };
  return html`<${Feed} items=${s.streamerbot_feed} empty=${empty} />`;
}

registerWidget("streamerbot.events", Events);
