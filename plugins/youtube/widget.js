const { channel, t } = window.DashHub;

channel.register("youtube", {
  text: {
    viewers: "youtube.viewers",
    off: "youtube.off_air",
    chat: "youtube.live_chat",
    write: "youtube.write_a_message",
    latest: "youtube.latest_messages",
    away: "youtube.not_connected",
    awayHint: "youtube.sign_in_from_extensions",
    delete: "youtube.delete_the_message",
    timeout: "youtube.time_out_10_minutes",
    ban: "youtube.ban",
    sure: "youtube.tap_again_to_ban",
  },
  more: (s) => [
    ["star", s.subscribers, "youtube.subscribers"],
    ["heart", s.likes, "youtube.likes"],
  ],
  quiet: (s) => (s.live ? ["youtube.no_messages_yet", "youtube.chat_messages_show_up_here"] : ["youtube.off_air", "youtube.the_chat_opens_with_the_stream"]),
  seen: "/p/youtube/seen",
  note: (s) => (s.chat === "paused" ? t("youtube.chat_paused", { time: s.back_at }) : s.chat === "slow" ? t("youtube.chat_slowed") : ""),
  writes: (s) => s.live,
});
