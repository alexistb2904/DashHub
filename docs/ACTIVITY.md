# Activity

Activity tracks what you use on the computer running DashHub. It ships with the app and is **off by default**. You can turn it on in **Extensions → Activity**. No IDE plug-in, game modification, DashHub account or external service is required. Tracking continues with the editor closed, with no browser connected, and with the Nest Hub turned off. It stops when the DashHub server stops.

## Set it up

1. Turn on Activity. There is nothing else to set up.
2. In the widget library, open **Activity** and add a widget. It shows your data right away, on the PC and on the Nest Hub. To show something else, pick another report in the widget settings. Reports are grouped under General, Development and AI, and Gaming. You can also add a starter from **Profiles**. A starter adds a new profile and page and leaves your layout alone.
3. The Activity page in **Extensions** shows your totals and top apps. Export and deletion are under **Export or erase history**. Pick a period in the widget settings or history view. Trends compare calendar periods, not rolling windows; a current week or month is usually incomplete.

| Level | What's collected |
|---|---|
| Essential | Foreground apps, categories, game classification, active and idle time where supported. |
| Standard | Essential, plus editor, project, language, Git branch when known, and signals from Agents when it is on. |
| Advanced | Standard; optionally remember file **names** by enabling the separate setting. No recursive project or file-content history. |

Use `app=category` in App categories, e.g. `*Minecraft*=gaming` or `Firefox=research`. You can define your own categories. Productivity is undefined until you pick categories. An unknown app is not treated as a game just because it is fullscreen. Game time means foreground time, not the hours a minimized game remains open. Steam, Epic, GOG, Xbox and Battle.net metadata are best effort; manual rules work for other games. Windows controller-aware idleness uses XInput; other controllers and platforms may still be treated as idle unless the OS reports input.

Project and language are inferred from the current editor's visible context. An open editor is not proof of typing or coding. Workspace management, virtual paths, unsaved files and products that hide titles can leave context blank. For supported IDEs the resolver uses bounded process and window information, a short walk toward a Git root and reads to Git HEAD; it does not walk the repository tree or call `git status`. Explicit project or filename metadata may not be visible on a specific OS. Window title patterns cover VS Code and derivatives, JetBrains IDEs, Visual Studio, Xcode, Eclipse, Zed, Sublime Text, Notepad++, Kate, terminal editors, Unity, Unreal, Godot and Roblox Studio. This is recognition and parsing, not a guarantee of full metadata for every combination.

## AI metrics

Activity subscribes to the built-in Agents state and existing structured events. It does not install hooks, read transcripts itself, or request more provider data. Human and agent time are tracked separately. Time when an agent is waiting for input or permissions isn't working time; the estimates stop at a bounded timeout when the source becomes silent. Agent time can continue while you play a game. Sum per agent is not the same as elapsed wall time: two agents working for the same minute count as one minute in **AI Activity**. Sub-agents do not inflate their parent's overlapping wall time.

**AI Assistance** is the share of observed development time that overlapped at least one observed agent working. It isn't the proportion of code produced by AI, and it does not account for inline completions or agents DashHub can't observe. Tasks are counted only with stable event IDs; edited-file events require a known successful source, and added/removed lines require usable structured evidence. Unobserved activity is not a failure or a reliable zero. Tokens and costs are not displayed: the data available from Agents doesn't establish reliable totals.

## Widgets and automations

The library shows ten Activity items. All 51 reports stay available from the **Report** setting of a widget. Chart reports reuse DashHub's existing stat, line, bar, pie, ranking, heatmap, goal and gauge components. Activity adds a timeline and a current-activity tile. Widget previews in the editor explicitly label example data. Filters, applicable periods, goals and chart formats live in widget settings. The Activity history panel is part of the existing Extensions UI.

Automations use DashHub's **When a condition is true** and **When a value changes** controls; they don't start another tracker. The following variables are available in the editor:

| Path | Example |
|---|---|
| `activity.active_seconds`, `activity.coding_seconds`, `activity.gaming_seconds`, `activity.ai_seconds` | Daily time rises past a threshold (in seconds). |
| `activity.app_seconds.<app>` | Daily foreground time for one app; the current app appears in the variable picker. App names in custom paths can use percent encoding, e.g. a period is `%2E`. |
| `activity.daily_goal`, `activity.weekly_goal` | A configured goal becomes true. |
| `activity.focus_session`, `activity.session_seconds` | A manual focus session starts/ends, or a foreground session runs long. |
| `activity.category`, `activity.project`, `activity.idle_return` | A category changes, a project changes, or the return-from-idle counter changes. |

The condition trigger fires on a false-to-true edge. A threshold reference refreshes at most every ten seconds and history checkpoints normally every 30 seconds; this isn't suitable for time-critical triggers. Activity actions include pause for a chosen duration, resume, start focus, and end focus. Manual focus sessions are separate from screen time, so overlapping with a regular app doesn't double-count your time.

## Storage and privacy

No raw window titles, full paths, file contents, keystrokes, screenshots, prompts, commands or agent replies are saved. Native input probes read last input or controller changes, not keys being typed. Filters can exclude apps, projects and categories using names or local wildcard rules. Exclusions apply to future tracking; remove existing matches in the history view if needed. Project, app and filename labels can still be personal; treat exported history as private.

History lives in the extension's private `storage/activity.db`. By default, the screens you paired (the Nest Hub, or a device you added in Access) see what their Activity widgets show. They never get exports or deletion controls. **What your screens see** can limit them to anonymous totals, or to nothing. A device you never added gets no history. Activity's automation state is PC-only. Neither profile exports nor ordinary screen layouts contain Activity history; saved Activity filters and custom labels are removed from shared profiles. Do not copy Activity values into shared variables or notifications if you want to keep those values private.

The SQLite limit remains 10 MiB. Sessions are intervals, not a row per tick. The last confirmed point is checkpointed about every 30 seconds, so a sudden power loss can lose the latest portion but doesn't create an overnight session. Details normally retain 90 days. Daily rollups keep about 400 days when space permits; older history becomes monthly. Under pressure, the app may discard fine detail or old rollups rather than exceed the quota. Timeline and exact per-session or per-hour views need saved details. Archived agent session counts are interval counts; if a filtered historical overlap can't be reconstructed reliably it is unavailable. The package limits the database pages; SQLite's WAL is a separate transient file truncated during maintenance. Deleting history compacts the SQLite file and clears the WAL. It does not erase backups, previously downloaded exports or storage-device snapshots.

Recent timestamps are stored as epochs and split at local calendar boundaries, including daylight-saving changes. Daily and monthly bins already rolled up keep the timezone in use when built; moving timezones doesn't retroactively relabel them.

## Platform support

| Platform | Foreground and idle | Verification |
|---|---|---|
| Windows 10 / 11 | WinEvent + existing foreground APIs; native last input, secure desktop detection, and supported XInput. No game injection. | Native contracts tested with fixtures; actual Windows session, lock/sleep and physical controllers not verified on this VM. |
| Linux X11 | XCB/EWMH foreground window and native XScreenSaver idle. Lock/sleep additionally use existing logind signals when available. | Native focus, title switch and idle reset ran on private Xvfb; full DashHub process, real browser and local test windows verified. |
| KDE Wayland | DashHub's KWin bridge; window metadata varies. If supported, compositor idle notifications. | Contracts tested; actual desktop permissions/lifecycle not verified. |
| Sway / Hyprland | Existing compositor IPC, plus advertised Wayland idle protocol when available. V1 can respect inhibitor policies and may not see idle during games. | No real compositor session in this run. |
| GNOME Wayland | Needs a compatible Focused Window Shell extension for foreground; Mutter idle is best effort. | No claim of support without Shell integration. No real session in this run. |
| macOS Intel / Apple Silicon | AppKit frontmost app, Quartz idle, Accessibility for title and fullscreen details where granted. The service doesn't grant itself permission. | Native contracts only; no physical Mac in this run. |

If the platform only exposes an app name, Activity shows just that. If idle is unavailable, its time is unknown; recent app time then reflects foreground presence. Workstations with unusual compositor setups can report no focused app without crashing the extension.

## Engineering notes

`System` provides one foreground stream to Activity and automatic profiles. `AppWatch` remains responsible for a different question (whether a configured process is running). Activity subscribes only when enabled and unpaused. No system collector is started solely for a disabled extension. Agent state arrives over a narrow in-process adapter, and SQLite uses DashHub's private worker. Report queries are bounded, cached and invalidated on writes; the renderer shares inflight requests across visible tiles. The SSE path restricts Activity automation data to loopback.

Design references: [ActivityWatch's event model](https://docs.activitywatch.net/en/latest/buckets-and-events.html), [WakaTime plug-in guide](https://wakatime.com/help/creating-plugin), and [Code Time for VS Code](https://github.com/swdotcom/swdc-vscode). Activity uses consolidated intervals like an event tracker but cannot get editor-level observations the WakaTime and Code Time editor hooks provide. Its implementation depends on DashHub's existing extension runtime, not on any of those trackers.
