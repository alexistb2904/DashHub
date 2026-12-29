const { t, studio } = window.DashHub;

studio.register("streamlabs", {
  monitor: (s) =>
    ({
      off: { title: t("streamlabs.camera_off"), hint: t("streamlabs.camera_off_hint"), start: true },
      missing: { title: t("streamlabs.camera_missing"), hint: t("streamlabs.camera_missing_hint") },
      elsewhere: { title: t("streamlabs.camera_elsewhere"), hint: t("streamlabs.camera_elsewhere_hint") },
    })[s.camera] ?? null,
  off: (s) =>
    s?.status !== "auth"
      ? { title: t("streamlabs.not_connected"), hint: t("streamlabs.not_connected_hint") }
      : s.needs_token
        ? { title: t("streamlabs.api_token_missing"), hint: t("streamlabs.add_the_api_token") }
        : { title: t("streamlabs.api_token_refused"), hint: t("streamlabs.check_the_api_token") },
  feed: (s) => {
    const status = s?.feed_status;
    return {
      icon: "bell",
      title: t(status === "auth" ? "streamlabs.socket_token_refused_short" : "streamlabs.no_event_yet"),
      hint:
        status === "auth"
          ? t("streamlabs.check_the_socket_token")
          : status === "ready"
            ? t("streamlabs.no_event_yet_hint")
            : status === "connecting" || status === "off"
              ? t("streamlabs.connecting_to_events")
              : t("streamlabs.add_the_socket_token"),
    };
  },
});
