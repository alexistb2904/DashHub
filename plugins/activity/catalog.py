from dashhub.api import field, preset


REPORTS = {
    "general": (
        ("screen", "stat", "monitor"),
        ("categories", "piechart", "chart"),
        ("applications", "ranking", "app"),
        ("history", "linechart", "chart"),
        ("trends", "stat", "chart"),
        ("heatmap", "heatmap", "calendar"),
        ("daily_goal", "goal", "target"),
        ("weekly_goal", "goal", "target"),
        ("presence", "piechart", "clock"),
        ("away", "stat", "clock"),
        ("day_bounds", "day", "clock"),
        ("active_vs_idle", "piechart", "clock"),
        ("app_time", "stat", "app"),
        ("category_time", "stat", "layers"),
        ("sessions", "stat", "clock"),
        ("streak", "stat", "fire"),
        ("current_activity", "current", "monitor"),
        ("timeline", "timeline", "clock"),
        ("longest", "stat", "clock"),
        ("daily_average", "stat", "chart"),
        ("productivity", "piechart", "target"),
    ),
    "developer": (
        ("coding", "stat", "terminal"),
        ("coding_history", "linechart", "chart"),
        ("coding_heatmap", "heatmap", "calendar"),
        ("languages", "piechart", "terminal"),
        ("projects", "ranking", "folder"),
        ("editors", "ranking", "terminal"),
        ("branches", "ranking", "branch"),
        ("coding_goal", "goal", "target"),
        ("coding_streak", "stat", "fire"),
        ("coding_average", "stat", "clock"),
        ("ai_assistance", "stat", "sparkle"),
        ("ai_real", "stat", "sparkle"),
        ("ai_history", "linechart", "chart"),
        ("agents", "ranking", "sparkle"),
        ("ai_lines", "lines", "sparkle"),
        ("ai_edits", "stat", "note"),
        ("current_project", "current", "folder"),
        ("ai_vs_human", "barchart", "chart"),
        ("hours", "barchart", "clock"),
        ("development_sessions", "stat", "clock"),
        ("project_time", "stat", "folder"),
        ("language_time", "stat", "terminal"),
    ),
    "gaming": (
        ("gaming", "stat", "gamepad"),
        ("games", "ranking", "gamepad"),
        ("gaming_breakdown", "piechart", "gamepad"),
        ("gaming_history", "linechart", "chart"),
        ("gaming_heatmap", "heatmap", "calendar"),
        ("gaming_limit", "goal", "target"),
        ("gaming_longest", "stat", "clock"),
        ("gaming_vs_work", "piechart", "chart"),
        ("current_game", "current", "gamepad"),
        ("game_time", "stat", "gamepad"),
        ("gaming_sessions", "stat", "clock"),
        ("gaming_average", "stat", "clock"),
    ),
}

SIZE = {
    "stat": (4, 2), "goal": (4, 2), "ranking": (6, 4), "piechart": (6, 4),
    "barchart": (6, 4), "linechart": (6, 4), "heatmap": (8, 3), "current": (4, 2), "timeline": (8, 4),
    "day": (4, 2), "lines": (4, 2),
}
PERIODS = {
    "daily_goal": "day", "weekly_goal": "week", "coding_goal": "day", "gaming_limit": "day",
    "timeline": "day", "heatmap": "year", "coding_heatmap": "year", "gaming_heatmap": "year",
    "trends": "week", "history": "week", "coding_history": "week", "gaming_history": "week", "ai_history": "week",
    "daily_average": "week", "coding_average": "week",
}


def period(key):
    return PERIODS.get(key, "day")


def tile_kind(style):
    return f"activity.{style}" if style in ("current", "timeline") else "activity.summary"


def report_field(kind):
    choices = [(key, f"activity.{key}", f"activity.group_{group}")
               for group, reports in REPORTS.items() for key, style, _ in reports if tile_kind(style) == kind]
    return field("report", "activity.report", kind="select", default=choices[0][0], choices=choices)


FILTERS = [
    field(key, f"activity.filter_{key}", kind="remote", url=f"/p/activity/labels?dimension={key}", custom=True,
          default="", advanced=True)
    for key in ("app", "category", "project", "language", "game")
]
PERIOD = field("period", "activity.period", kind="select", default="",
               choices=[("", "activity.report_default"), *[(p, f"activity.period_{p}") for p in ("day", "week", "month", "year")]])
COLORS = [field("palette", "activity.palette", kind="palette", default=""),
          field("colors", "activity.colors", kind="namecolors", url="/p/activity/labels?report={report}", help="activity.colors_help")]
LABEL = field("label", "activity.custom_label", default="", advanced=True)
WIDGETS = (
    dict(type="activity.summary", label="activity.summary", icon="chart", w=4, h=2, may=[], fields=[
        report_field("activity.summary"), PERIOD,
        field("display", "activity.display", kind="select", default="",
              choices=[("", "activity.report_default"), *[(p, f"activity.style_{p}") for p in (
                  "stat", "linechart", "barchart", "piechart", "ranking", "heatmap", "goal", "gauge")]],
              help="activity.display_help", advanced=True),
        *COLORS,
        field("results", "activity.results", kind="number", default=5, advanced=True),
        field("goalMinutes", "activity.goal_minutes", kind="number", default=0, advanced=True, help="activity.goal_help"),
        *FILTERS, LABEL,
    ]),
    dict(type="activity.current", label="activity.current_activity", icon="monitor", w=4, h=2, may=[],
         fields=[report_field("activity.current"), LABEL]),
    dict(type="activity.timeline", label="activity.timeline", icon="clock", w=8, h=4, may=[],
         fields=[*FILTERS, LABEL]),
)

# The three widgets above already cover screen time, the current app and the timeline.
LIBRARY = {"applications", "categories", "history", "heatmap", "daily_goal", "coding", "gaming", "presence", "ai_lines"}
PRESETS = []
for reports in REPORTS.values():
    for key, style, icon in reports:
        w, h = SIZE[style]
        item = preset(f"activity.{key}", icon, tile_kind(style), w, h,
                      report=key, chart=style, reportPeriod=period(key), icon=icon, requires="activity")
        if key not in LIBRARY:
            item["hidden"] = True
        PRESETS.append(item)
