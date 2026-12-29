const { channel, html, live: state = window.DashHub.state, registerWidget, t, Feed } = window.DashHub;

channel.register("twitch", {
  text: {
    viewers: "twitch.viewers",
    off: "twitch.off_air",
    chat: "twitch.live_chat",
    write: "twitch.write_a_message",
    latest: "twitch.latest_messages",
    away: "twitch.not_connected",
    awayHint: "twitch.sign_in_from_extensions",
    delete: "twitch.delete_the_message",
    timeout: "twitch.time_out_10_minutes",
    ban: "twitch.ban",
    sure: "twitch.tap_again_to_ban",
  },
  more: (s) => [
    ["heart", s.followers, "twitch.followers"],
    ["film", s.ad_at, "twitch.next_ad"],
  ],
  quiet: (s) => (s.events ? ["twitch.no_messages_yet", "twitch.chat_messages_show_up_here"] : ["twitch.connecting_to_events"]),
});

function Events() {
  const s = state.value,
    on = s.twitch?.connected;
  const [title, hint] = !on
    ? ["twitch.not_connected", "twitch.sign_in_from_extensions"]
    : s.twitch.events
      ? ["twitch.no_events_yet", "twitch.follows_subs_cheers_and_raids_show"]
      : ["twitch.connecting_to_events"];
  return html`<${Feed} items=${s.twitch_feed} empty=${{ icon: "bell", title: t(title), hint: hint && t(hint) }} />`;
}

registerWidget("twitch.events", Events);
