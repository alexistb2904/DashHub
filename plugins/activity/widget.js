const { h, hooks, editing, plugins, online, registerWidget, widgetFor, formatMetric, now, locale, t, Icon, Empty } = window.DashHub;
const { useEffect, useRef, useState } = hooks;

const FILTERS = ["app", "category", "project", "language", "game"];
const REFRESH = 15_000;
const PRIVATE = new Set([401, 403]);
const MAX_REQUESTS = 3;
const LIMIT = 80;
const KEEP = 5 * 60_000;
const AHEAD = 2_000;

const requests = new Map();
let busy = 0;
let timer;

function tick() {
  if (document.hidden || !online.peek()) return;
  for (const [url, entry] of requests) {
    if (busy === MAX_REQUESTS) break;
    if (!entry.listen.size || entry.controller || Date.now() - entry.at < REFRESH) continue;
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 8_000);
    entry.controller = controller;
    busy++;
    fetch(url, { signal: controller.signal, cache: "no-store" })
      .then(async (response) => (response.ok ? { data: await response.json() } : { error: PRIVATE.has(response.status) ? "private" : "unavailable" }))
      .catch(() => ({ error: "unavailable" }))
      .then((result) => {
        if (entry.controller !== controller) return;
        entry.at = Date.now();
        entry.result = result;
        for (const notify of entry.listen) notify(result);
      })
      .finally(() => {
        clearTimeout(timeout);
        if (entry.controller === controller) entry.controller = undefined;
        busy--;
        tick();
      });
  }
}

function listen(url, callback) {
  let entry = requests.get(url);
  if (!entry) {
    entry = { at: 0, listen: new Set() };
    requests.set(url, entry);
  }
  clearTimeout(entry.drop);
  entry.listen.add(callback);
  if (entry.result) callback(entry.result);
  if (!timer) {
    timer = setInterval(tick, REFRESH);
    document.addEventListener("visibilitychange", tick);
  }
  tick();
  return () => {
    entry.listen.delete(callback);
    if (entry.listen.size) return;
    entry.controller?.abort();
    entry.controller = undefined;
    // A page reopened soon after shows its last numbers at once while they refresh. Left longer, they are dropped.
    entry.drop = setTimeout(() => {
      requests.delete(url);
      if (requests.size) return;
      clearInterval(timer);
      timer = undefined;
      document.removeEventListener("visibilitychange", tick);
    }, KEEP);
  };
}

function urlFor(w, period) {
  const params = new URLSearchParams({ period, limit: "40" });
  for (const key of FILTERS) if (typeof w[key] === "string" && w[key].trim()) params.set(key, w[key].trim().slice(0, 120));
  return `/p/activity/metrics?${params}`;
}

function useActivity(w, period) {
  const ref = useRef(null);
  const [visible, setVisible] = useState(false);
  const [result, setResult] = useState(null);
  const preview = editing.value;
  const connected = online.value;
  const url = urlFor(w, period);
  useEffect(() => {
    if (preview || !ref.current) return;
    if (!("IntersectionObserver" in window)) {
      setVisible(true);
      return;
    }
    const observer = new IntersectionObserver(([entry]) => setVisible(entry.isIntersecting));
    observer.observe(ref.current);
    return () => observer.disconnect();
  }, [preview]);
  useEffect(() => {
    if (!connected || !visible || preview || w.activityPrivate) return;
    return listen(url, (entry) => setResult({ ...entry, url }));
  }, [connected, visible, preview, url, w.activityPrivate]);
  // Asked once for a page nobody opened yet, so its numbers are drawn when it opens.
  useEffect(() => {
    if (!connected || visible || preview || w.activityPrivate || result?.url === url) return;
    const wait = setTimeout(() => {
      const stop = listen(url, (entry) => {
        setResult({ ...entry, url });
        queueMicrotask(() => stop());
      });
    }, AHEAD);
    return () => clearTimeout(wait);
  }, [connected, visible, preview, url, w.activityPrivate]);
  return [
    ref,
    preview
      ? { data: EXAMPLE, preview: true }
      : w.activityPrivate
        ? { error: "private" }
        : !connected
          ? { error: "unavailable" }
          : (result?.url === url ? result : requests.get(url)?.result) || {},
  ];
}

function labelFor(key) {
  const n = key?.toLowerCase();
  const translatedKey = n === "gaming" ? "gaming_category" : n;
  const path = `activity.${translatedKey}`;
  if (CATEGORY_KEYS.has(n)) return t(path);
  return key || t("activity.unknown");
}

const CATEGORY_KEYS = new Set([
  "development",
  "gaming",
  "navigation",
  "browsing",
  "communication",
  "work",
  "study",
  "studies",
  "creation",
  "music",
  "entertainment",
  "system",
  "other",
  "active",
  "idle",
  "locked",
  "asleep",
  "untracked",
  "manual",
  "human",
  "ai",
]);

function describe(w, fallback) {
  const key = w.report || fallback;
  const preset = plugins.value.find((plugin) => plugin.id === "activity")?.presets.find((p) => p.widget.report === key);
  return {
    key,
    label: w.label || preset?.label || t(`activity.${key}`),
    icon: preset?.icon || w.icon || "chart",
    period: ["day", "week", "month", "year"].includes(w.period) ? w.period : preset?.widget.reportPeriod || "day",
    chart: preset?.widget.chart || "stat",
  };
}

function Box({ frame, result, children, note }) {
  const problem = result.error;
  return h(
    "div",
    { ref: frame, class: `activity-box${result.preview ? " activity-preview" : ""}`, title: note },
    result.preview && h("span", { class: "activity-example" }, t("activity.example")),
    problem
      ? h(Empty, {
          icon: problem === "private" ? "lock" : "chart",
          title: t(`activity.${problem}`),
          hint: t(`activity.${problem}_hint`),
        })
      : !result.data
        ? h("span", { class: "activity-loading", role: "status" }, t("activity.loading"))
        : children
  );
}

const metric = ({ label, value }) => ({ label, value });
const series = new Set(["history", "coding_history", "gaming_history", "ai_history"]);
const heat = new Set(["heatmap", "coding_heatmap", "gaming_heatmap"]);
const count = new Set(["sessions", "streak", "coding_streak", "ai_edits", "development_sessions", "gaming_sessions"]);
const requiredFilter = { app_time: "app", category_time: "category", project_time: "project", language_time: "language", game_time: "game" };
const alias = {
  trends: "screen",
  app_time: "screen",
  category_time: "screen",
  project_time: "coding",
  language_time: "coding",
  game_time: "gaming",
  daily_goal: "screen",
  weekly_goal: "screen",
  coding_goal: "coding",
  gaming_limit: "gaming",
  gaming_breakdown: "games",
  hours: "coding_hours",
};
const goalKey = { daily_goal: "goal_daily", weekly_goal: "goal_weekly", coding_goal: "coding_goal", gaming_limit: "gaming_limit" };
const AWAY = new Set(["active_vs_idle", "presence", "away"]);
const deepContext = new Set(["languages", "projects", "branches", "project_time", "language_time"]);
const ai = new Set(["ai_assistance", "ai_real", "ai_history", "agents", "ai_edits", "ai_lines", "ai_vs_human"]);

function displayFor(w, report, data, preview) {
  const { key, chart, label, icon } = report;
  const m = alias[key] || key;
  if (!preview && requiredFilter[key] && !w[requiredFilter[key]]?.trim?.()) return unavailable("select_filter", icon);
  if (ai.has(key) && data.ai_available === false) return unavailable("unavailable_ai", icon);
  if (AWAY.has(key) && data.idle_available === false) return unavailable("unavailable_idle", icon);
  if (deepContext.has(key) && data.mode === "essential") return unavailable("unavailable_context", icon);
  if (key === "ai_lines") return linesTile(report, data);
  if (key === "day_bounds") return dayTile(report, data);
  let value = data[m];
  const composite = (all) => (all.every((row) => row.value == null) ? undefined : all.filter((row) => row.value != null));
  const row = (label, value) => metric({ label, value });
  if (key === "ai_vs_human") {
    value = composite([row("human", data.coding), row("ai", data.ai_real)]);
  } else if (key === "active_vs_idle") {
    value = composite([row("active", data.screen), row("idle", data.idle)]);
  } else if (key === "gaming_vs_work") {
    value = composite([row("gaming", data.gaming), row("other", data.screen == null || data.gaming == null ? null : Math.max(0, data.screen - data.gaming))]);
  }
  if (data.shared === false || value === undefined) return h(Empty, { icon: "lock", title: t("activity.unavailable_screen"), hint: t("activity.private_hint") });
  if (value === null || (Array.isArray(value) && !value.some((x) => Number(x.value) > 0))) {
    return unavailable(key === "productivity" ? "no_productive" : "empty", icon);
  }

  const asRows = Array.isArray(value);
  const chronological = series.has(key) || key === "hours";
  const isHeat = heat.has(key);
  const goal = (Number(w.goalMinutes) > 0 ? Math.min(Number(w.goalMinutes), 10_080) * 60 : Number(data[goalKey[key]])) || 0;
  let show = w.display || chart;
  if (asRows && !(chronological ? ["linechart", "barchart"] : isHeat ? ["heatmap"] : ["piechart", "ranking", "barchart"]).includes(show)) show = chart;
  if (!asRows && !["stat", "goal", "gauge"].includes(show)) show = chart;
  if (key === "ai_vs_human" && show === "piechart") show = "barchart";
  if ((show === "goal" || show === "gauge") && !goal) return unavailable("select_goal", icon);

  const categoryKeys = Object.create(null);
  if (asRows && ["categories", "productivity", "active_vs_idle", "presence", "gaming_vs_work", "ai_vs_human"].includes(key)) {
    value = value.map((r) => {
      const shown = labelFor(r.label);
      categoryKeys[shown] = r.label;
      return row(shown, r.value);
    });
  }
  const Component = widgetFor(show);
  if (!Component) return unavailable("unavailable", icon);
  const max = show === "gauge" ? goal / 60 : chronological ? LIMIT : Math.max(2, Math.min(20, Number(w.results) || 5));
  const compare = key === "trends";
  const fmt = count.has(key) ? "full" : key === "ai_assistance" ? "percent" : "minutes";
  const dataForChart = {
    value: show === "gauge" ? value / 60 : value,
    previous: data.previous?.[m],
    history: data.history,
    categoryKeys,
    today: data.today,
  };
  return h(Component, {
    data: dataForChart,
    w: {
      ...w,
      colors: Array.isArray(w.colors) ? w.colors.map((c) => ({ ...c, name: labelFor(String(c?.name ?? "")) })) : undefined,
      type: show,
      path: "value",
      label,
      icon,
      goal,
      format: fmt,
      max,
      labelKey: "label",
      valueKey: "value",
      share: false,
      neutral: true,
      compactFit: true,
      hideTotal: key === "ai_vs_human",
      weeks: report.period === "year" ? 53 : report.period === "month" ? 5 : 4,
      unit: show === "gauge" ? "min" : key.endsWith("streak") ? t("activity.days_unit") : "",
      compare: compare ? "previous" : "",
      trend: compare ? "history" : "",
      trendKey: "value",
    },
  });
}

function tile({ icon, label }, main, meta) {
  return h(
    "div",
    { class: "activity-current" },
    h("span", { class: "value-head" }, h(Icon, { name: icon, size: 18 }), h("span", null, label)),
    h("strong", null, main),
    h("span", { class: "activity-current-meta", "data-fit": "" }, meta)
  );
}

function linesTile(report, data) {
  if (data.ai_added === undefined) return h(Empty, { icon: "lock", title: t("activity.unavailable_screen"), hint: t("activity.private_hint") });
  if (!data.ai_edits) return unavailable("no_ai_lines", report.icon);
  const n = (value) => Number(value || 0).toLocaleString(locale());
  return tile(report, `+${n(data.ai_added)} −${n(data.ai_removed)}`, [
    t("activity.edits_count", { n: n(data.ai_edits) }),
    data.ai_unmeasured > 0 && h("span", null, t("activity.unmeasured_count", { n: n(data.ai_unmeasured) })),
  ]);
}

function dayTile(report, data) {
  const day = data.day_bounds;
  if (day === undefined) return h(Empty, { icon: "lock", title: t("activity.unavailable_screen"), hint: t("activity.private_hint") });
  if (!day) return unavailable("empty", report.icon);
  const from = day.arrival ? clockTime(day.arrival) : t("activity.since_yesterday");
  return tile(
    report,
    `${from} – ${day.departure ? clockTime(day.departure) : t("activity.still_here")}`,
    t("activity.breaks_count", { n: day.breaks, time: formatMetric(day.break_seconds, "minutes") })
  );
}

function unavailable(reason, icon) {
  return h(Empty, { icon, title: t(`activity.${reason}`), hint: t(`activity.${reason}_hint`) });
}

function Summary({ w }) {
  const report = describe(w, "screen");
  const [frame, result] = useActivity(w, report.period);
  const note = report.key === "ai_assistance" ? t("activity.ai_metric_note") : undefined;
  return h(Box, { frame, result, note: report.key === "ai_lines" ? t("activity.ai_lines_note") : note }, result.data && displayFor(w, report, result.data, result.preview));
}

function clockTime(seconds) {
  return new Date(seconds * 1000).toLocaleTimeString(locale(), { hour: "2-digit", minute: "2-digit" });
}

function Timeline({ w }) {
  const report = describe(w, "timeline");
  const [frame, result] = useActivity(w, "day");
  const list = result.data?.timeline;
  let content = !Array.isArray(list) ? h(Empty, { icon: "lock", title: t("activity.unavailable_screen") }) : h(Empty, { icon: "clock", title: t("activity.no_timeline") });
  if (Array.isArray(list) && list.length) {
    content = h(
      "div",
      { class: "activity-timeline" },
      h("span", { class: "value-head" }, h(Icon, { name: report.icon, size: 18 }), h("span", null, report.label)),
      h(
        "ol",
        { "aria-label": report.label, "data-noswipe": "", tabIndex: 0 },
        list
          .slice(0, 50)
          .map((s, i) =>
            h(
              "li",
              { key: `${s.start}-${i}`, class: `activity-event${s.kind === "idle" ? " is-idle" : ""}` },
              h("time", { dateTime: new Date(s.start * 1000).toISOString() }, clockTime(s.start)),
              h("span", { title: s.app }, s.app || labelFor(s.kind)),
              h("span", null, formatMetric(Math.max(0, s.end - s.start), "minutes"))
            )
          )
      )
    );
  }
  return h(Box, { frame, result }, content);
}

function Current({ w }) {
  const report = describe(w, "current_activity");
  const [frame, result] = useActivity(w, "day");
  const data = result.data?.current;
  const key = { current_game: "game", current_project: "project" }[report.key] || "app";
  const status = data?.status || "unavailable";
  const label = data?.[key];
  let content;
  if (!data) content = h(Empty, { icon: "lock", title: t("activity.unavailable_screen") });
  else if (!label || status !== "active") {
    const why = { game: "no_game", project: "no_project", app: "no_activity" }[key];
    content = h(Empty, { icon: report.icon, title: t(`activity.${status === "active" ? why : status}`) });
  } else {
    // now is the hub's shared clock (one timer, not one per tile).
    const seconds = result.preview || !Number.isFinite(data.since) ? data.duration : Math.max(data.duration || 0, (now() || Date.now() / 1000) - data.since);
    content = h(
      "div",
      { class: "activity-current" },
      h("span", { class: "value-head" }, h(Icon, { name: report.icon, size: 18 }), h("span", null, report.label)),
      h(
        "strong",
        { title: label },
        data.icon_id &&
          key === "app" &&
          h("img", {
            alt: "",
            width: 20,
            height: 20,
            src: `/p/activity/icon?app=${encodeURIComponent(data.icon_id)}`,
            onError: (event) => {
              event.currentTarget.hidden = true;
            },
          }),
        label
      ),
      h(
        "span",
        { class: "activity-current-meta", "data-fit": "" },
        formatMetric(seconds, "minutes"),
        data.category && h("span", null, labelFor(key === "game" ? "gaming" : data.category))
      )
    );
  }
  return h(Box, { frame, result }, content);
}

const exampleRows = (items) => items.map(([label, value]) => ({ label, value }));
const days = (base) =>
  Array.from({ length: 53 * 7 }, (_, i) => {
    const d = new Date();
    d.setDate(d.getDate() - (53 * 7 - 1 - i));
    const label = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
    return { label, value: ((i * 13 + Math.floor(i / 7) * 3) % 31) * base };
  });
const today = Date.now() / 1000;
const EXAMPLE = {
  screen: 14880,
  coding: 8640,
  gaming: 4440,
  idle: 2040,
  ai_real: 2220,
  ai_assistance: 17.4,
  ai_edits: 9,
  ai_added: 412,
  ai_removed: 96,
  ai_unmeasured: 0,
  away: 5640,
  day_bounds: { arrival: new Date().setHours(8, 40, 0, 0) / 1000, departure: null, breaks: 3, break_seconds: 4500 },
  presence: [
    { label: "active", value: 14880 },
    { label: "idle", value: 2040 },
    { label: "locked", value: 3600 },
  ],
  sessions: 18,
  streak: 3,
  longest: 4680,
  daily_average: 13500,
  coding_streak: 2,
  coding_average: 7320,
  development_sessions: 6,
  gaming_longest: 3540,
  gaming_sessions: 2,
  gaming_average: 2220,
  goal_daily: 18000,
  goal_weekly: 72000,
  coding_goal: 10800,
  gaming_limit: 7200,
  applications: exampleRows([
    ["Visual Studio Code", 8640],
    ["Minecraft", 4440],
    ["Firefox", 1320],
    ["Discord", 480],
  ]),
  productivity: exampleRows([
    ["development", 8640],
    ["communication", 480],
  ]),
  categories: exampleRows([
    ["development", 8640],
    ["gaming", 4440],
    ["browsing", 1320],
    ["communication", 480],
  ]),
  games: exampleRows([
    ["Minecraft", 3540],
    ["Portal 2", 900],
  ]),
  projects: exampleRows([
    ["sample-site", 6360],
    ["sample-cli", 2280],
  ]),
  editors: exampleRows([
    ["Visual Studio Code", 6360],
    ["Zed", 2280],
  ]),
  languages: exampleRows([
    ["Python", 4680],
    ["TypeScript", 3360],
    ["CSS", 600],
  ]),
  branches: exampleRows([
    ["main", 4680],
    ["feature/example", 3960],
  ]),
  agents: exampleRows([
    ["Claude Code", 1620],
    ["Codex", 600],
  ]),
  history: days(520).slice(-7),
  coding_history: days(270).slice(-7),
  gaming_history: days(180).slice(-7),
  ai_history: days(70).slice(-7),
  heatmap: days(520),
  coding_heatmap: days(270),
  gaming_heatmap: days(180),
  coding_hours: Array.from({ length: 24 }, (_, i) => ({ label: `${String(i).padStart(2, "0")}:00`, value: i < 8 ? 0 : ((i * 13) % 19) * 180 })),
  previous: { screen: 12120 },
  current: { app: "Visual Studio Code", project: "sample-site", language: "Python", game: "Minecraft", category: "development", status: "active", duration: 1740 },
  timeline: [
    { start: today - 1740, end: today, app: "Visual Studio Code", kind: "active" },
    { start: today - 2940, end: today - 1740, app: "Firefox", kind: "active" },
    { start: today - 3960, end: today - 2940, kind: "idle" },
    { start: today - 6060, end: today - 3960, app: "Minecraft", kind: "active" },
  ],
};

registerWidget("activity.summary", Summary);
registerWidget("activity.current", Current);
registerWidget("activity.timeline", Timeline);
