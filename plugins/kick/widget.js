const { channel, html, live: state = window.DashHub.state, registerWidget, t, Feed } = window.DashHub;

channel.register("kick", {
  text: {
    viewers: "kick.viewers",
    off: "kick.off_air",
    chat: "kick.live_chat",
    write: "kick.write_a_message",
    latest: "kick.latest_messages",
    away: "kick.not_connected",
    awayHint: "kick.sign_in_from_extensions",
    delete: "kick.delete_the_message",
    timeout: "kick.time_out_10_minutes",
    ban: "kick.ban",
    sure: "kick.tap_again_to_ban",
  },
  more: (s) => [["star", s.subscribers, "kick.subscribers"]],
  quiet: (s) => (s.heard ? ["kick.no_messages_yet", "kick.chat_messages_show_up_here"] : ["kick.events_not_set_up", "kick.events_not_set_up_hint"]),
});

function Events() {
  const s = state.value,
    on = s.kick?.connected;
  const [title, hint] = !on
    ? ["kick.not_connected", "kick.sign_in_from_extensions"]
    : s.kick.heard
      ? ["kick.no_events_yet", "kick.follows_subs_and_gifts_show"]
      : ["kick.events_not_set_up", "kick.events_not_set_up_hint"];
  return html`<${Feed} items=${s.kick_feed} empty=${{ icon: "bell", title: t(title), hint: hint && t(hint) }} />`;
}

registerWidget("kick.events", Events);
