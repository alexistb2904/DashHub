# Activity

Activity tracks what you use on the computer running DashHub. It ships with the app and is **off by default**. You can turn it on in **Extensions → Activity**. No IDE plug-in, game modification, DashHub account or external service is required. Tracking continues with the editor closed, with no browser connected, and with the Nest Hub turned off. It stops when the DashHub server stops.

## Set it up

1. Turn on Activity. There is nothing else to set up.
2. In the widget library, open **Activity** and add a widget. It shows your data right away, on the PC and on the Nest Hub. To show something else, pick another report in the widget settings. Reports are grouped under General, Development and AI, and Gaming. You can also add a starter from **Profiles**. A starter adds a new profile and page and leaves your layout alone.
3. The Activity page in **Extensions** shows your time at the PC, the time away, the lines changed by AI and your top apps and projects. Export and deletion are under **Export or erase history**. Trends compare calendar periods, so the current week or month is usually incomplete.
4. **Pause for an hour** on the same page stops the recording. There are also Pause and Resume actions for a key on your screens.

| Level | What's collected |
|---|---|
| Essential | Foreground apps, categories, game classification, active and idle time where supported. |
| Standard | Essential, plus editor, project, language, Git branch when known, and signals from Agents when it is on. |
| Advanced | Standard, and can remember file **names** by enabling the separate setting. No recursive project or file-content history. |

Use `app=category` in App categories, e.g. `*Notion*=study` or `Firefox=research`. You can define your own categories. Productivity is undefined until you pick categories.

## Time at the PC

Every minute of the day goes into one of these, and together they add up to the time since midnight:

| Shown as | Meaning |
|---|---|
| Time at the PC | You used the keyboard, the mouse or a controller recently, or a video or a call was playing. |
| Time away | Nothing was touched for longer than **Count as idle after**, the PC was locked, the screen saver was on, another account was in use, or the PC was asleep. |
| Not tracked | DashHub was closed, Activity was off or paused, or the system could not tell. |

- Once you count as away, the time goes back to your last key press or click. With the limit at five minutes, those five minutes are not counted as time at the PC.
- A film or a call keeps you at the PC for up to three hours without touching anything. A browser, a video player, a chat app or a game has to be in front, and Windows has to be keeping the screen on for it. You can turn this off with **Count films and calls as time at the PC**. It works on Windows only.
- **First seen** and **left at** are the first and last moments you were at the PC that day. If you were already there at midnight, the day starts with **Since yesterday**.
- A break is five minutes or more away between those two moments. A session is the time between two breaks, whatever apps you used.
- When DashHub restarts, the minutes it was closed show as not tracked. They are never guessed.
- In the year view, days older than your detailed history count each app change as a session, so that number is higher than it should be.

## Games

Game time is the time a game is in front, not the time it stays open in the background. The overlay of Steam, the Xbox Game Bar or a similar tool does not end it. Switching to another window does.

DashHub recognizes the games of the launchers it knows (Steam, Epic, GOG, Xbox, Battle.net, Riot, EA, Ubisoft, Amazon, itch and Rockstar), the games you added yourself, Minecraft Java and Bedrock, and the games Windows itself has registered. An unknown app is not treated as a game only because it is fullscreen. If a game is missed, add it in App categories, for example `MyGame.exe=gaming`.

Playing with a controller, a wheel or a flight stick counts as being at the PC while a game is in front. This works on Windows. On other systems, a long session without the keyboard or the mouse can count as time away.

## Projects and languages

Project and language are inferred from the current editor's visible context. An open editor is not proof of typing or coding. Workspace management, virtual paths, unsaved files and products that hide titles can leave context blank. For supported IDEs the resolver uses bounded process and window information, a short walk toward a Git root and reads to Git HEAD. It does not walk the repository tree or call `git status`. Explicit project or filename metadata may not be visible on a specific OS. Window title patterns cover VS Code and derivatives, JetBrains IDEs, Visual Studio, Xcode, Eclipse, Zed, Sublime Text, Notepad++, Kate, terminal editors, Unity, Unreal, Godot and Roblox Studio. This is recognition and parsing, not a guarantee of full metadata for every combination.

## Lines changed by AI

These are the lines that your AI agents added and removed in files, edit by edit. If an agent writes a line and then rewrites it, that is two lines added and one removed. The total is the work done, so it is usually higher than what `git diff` shows at the end of the day.

Counted:

- Edits made with the agent's own tools: new files, changes, deleted files and notebooks.
- Files changed by a command the agent ran, such as a formatter, when DashHub can tell which files changed.
- Edits by background agents, sub-agents and agents on another PC that sends its agents to this one.

Not counted:

- Lines you type yourself, and suggestions you accept while typing.
- Edits that failed or that you refused.
- Files that git moves around: checkout, pull, merge, stash and similar commands.
- Lock files, minified files, installed packages and files that are not text.
- Changes to line endings only.
- Edits made while DashHub was closed or Activity was paused. They are not added later.

When DashHub knows that an agent changed something but not how much, it does not guess. The report shows how many edits were **not measured**, and their lines are not in the total. This happens mostly with commands that end with an error or write files DashHub could not identify, with files over 1 MB, and with agents that say nothing about their edits.

A command that does not show that it writes files, such as a script of your own, can be missed without appearing as not measured. Claude Code reports what most of its commands changed, so this mainly concerns the other agents.

| Agent | Lines |
|---|---|
| Claude Code, Codex, Copilot CLI, OpenCode, Gemini CLI | Counted from what the agent reports, or from the files it names. |
| Amp | Edits and new files are counted. A file written over in one go is not measured, and on Linux neither is a new file. |
| Cursor, Cline, Pi, Hermes and other agents connected through hooks | Counted when the agent names the file. Otherwise the edit is not measured. |
| Codex commands that write files | Not measured. Codex does not say which files changed. |

## AI time

**AI Activity** is the time at least one agent was working. Two agents working for the same minute count as one minute. A second report adds up the time of each agent. Time spent waiting for your answer or your permission is not work. When an agent goes silent, its time stops after two minutes, and the gap is filled in if it speaks again within ten minutes, for example after a long build.

**AI Assistance** is the share of your coding time during which an agent was working. It is not the share of code written by AI.

Activity reads what the AI Agents extension already knows, so it needs that extension to be on. Tokens and costs are not shown here.

## Don't count

**Don't count** in the Activity settings holds everything you want left out. Pick apps, games, projects, websites, categories or agents from the list, or type a name. `Work-*` covers every name that starts with Work-. You can also leave out a whole kind of activity: all work by AI agents, the lines changed by AI, the time away or the file names.

On the Activity page, each app and project has a **Don't count** button. You can undo it on the spot, and erase what was already recorded. Without that, the earlier history stays.

By default, the time in something you left out still counts as time at the PC, with no name, category or project, so the day still adds up. To leave out the time as well, set **Time in what you don't count** to **Don't record it at all**. That time then shows as not tracked.

Websites are recognized from the window title while the browser is in front. If your browser is not recognized, add it in App categories, for example `mybrowser=navigation`. The title is checked and then forgotten. A site that does not put its name in the title can't be recognized.

## Widgets and automations

The library shows nine Activity items. All 55 reports stay available from the **Report** setting of a widget. Chart reports reuse DashHub's existing stat, line, bar, pie, ranking, heatmap, goal and gauge components. Activity adds a timeline and a current-activity tile. Widget previews in the editor explicitly label example data. Filters, applicable periods, goals and chart formats live in widget settings. The Activity history panel is part of the existing Extensions UI.

Automations use DashHub's **When a condition is true** and **When a value changes** controls. They don't start another tracker. The following variables are available in the editor:

| Path | Example |
|---|---|
| `activity.active_seconds`, `activity.coding_seconds`, `activity.gaming_seconds`, `activity.ai_seconds` | Daily time rises past a threshold (in seconds). |
| `activity.app_seconds.<app>` | Daily foreground time for one app. The current app appears in the variable picker. App names in custom paths can use percent encoding, e.g. a period is `%2E`. |
| `activity.daily_goal`, `activity.weekly_goal` | A configured goal becomes true. |
| `activity.focus_session`, `activity.session_seconds` | A manual focus session starts/ends, or a foreground session runs long. |
| `activity.category`, `activity.project`, `activity.idle_return` | A category changes, a project changes, or the return-from-idle counter changes. |

The condition trigger fires on a false-to-true edge. A threshold reference refreshes at most every ten seconds and history checkpoints normally every 30 seconds, so this isn't suitable for time-critical triggers. Activity actions include pause for a chosen duration, resume, start focus, and end focus. Manual focus sessions are separate from screen time, so overlapping with a regular app doesn't double-count your time.

## Storage and privacy

No raw window titles, full paths, file contents, keystrokes, screenshots, prompts, commands or agent replies are saved. DashHub reads when the last input happened, never which key was pressed. To count the lines a command changed, the AI Agents extension compares the files before and after in memory, and keeps only the two numbers. What you put in **Don't count** leaves no name in the history. Names of apps, projects and files can still be personal, so treat an exported history as private.

History lives in the extension's private `storage/activity.db`. By default, the screens you paired (the Nest Hub, or a device you added in Access) see what their Activity widgets show. They never get exports or deletion controls. **What your screens see** can limit them to anonymous totals, or to nothing. A device you never added gets no history. Activity's automation state is PC-only. Neither profile exports nor ordinary screen layouts contain Activity history. Saved Activity filters and custom labels are removed from shared profiles. Do not copy Activity values into shared variables or notifications if you want to keep those values private.

The SQLite limit remains 10 MiB. Sessions are intervals, not a row per tick. The last confirmed point is checkpointed about every 30 seconds, so a sudden power loss can lose the latest portion but doesn't create an overnight session. Details normally retain 90 days. Daily rollups keep about 400 days when space permits. Older history becomes monthly. Under pressure, the app may discard fine detail or old rollups rather than go over the limit. Timeline and exact per-session or per-hour views need saved details. Archived agent session counts are interval counts. If a filtered historical overlap can't be reconstructed reliably it is unavailable. The package limits the database pages. SQLite's WAL is a separate temporary file, truncated during maintenance. Deleting history compacts the SQLite file and clears the WAL. It does not erase backups, previously downloaded exports or storage-device snapshots.

Recent timestamps are stored as epochs and split at local calendar boundaries, including daylight-saving changes. Daily and monthly bins already rolled up keep the timezone in use when built. Moving timezones doesn't retroactively relabel them.

## Platform support

| Platform | Foreground and idle | Verification |
|---|---|---|
| Windows 10 / 11 | WinEvent + existing foreground APIs, native last input, lock screen, screen saver and account switching, apps that keep the screen on, and controllers. No game injection. | Native contracts tested with fixtures. Real foreground windows and last input verified. Real lock, sleep and physical controllers not verified. |
| Linux X11 | XCB/EWMH foreground window and native XScreenSaver idle. Lock/sleep additionally use existing logind signals when available. | Native focus, title switch and idle reset ran on private Xvfb, full DashHub process, real browser and local test windows verified. |
| KDE Wayland | DashHub's KWin bridge, window metadata varies. If supported, compositor idle notifications. | Contracts tested, actual desktop permissions/lifecycle not verified. |
| Sway / Hyprland | Existing compositor IPC, plus advertised Wayland idle protocol when available. V1 can respect inhibitor policies and may not see idle during games. | No real compositor session in this run. |
| GNOME Wayland | Needs a compatible Focused Window Shell extension for foreground. Mutter idle is best effort. | No claim of support without Shell integration. No real session in this run. |
| macOS Intel / Apple Silicon | AppKit frontmost app, Quartz idle, Accessibility for title and fullscreen details where granted. The service doesn't grant itself permission. | Native contracts only, no physical Mac in this run. |

If the platform only exposes an app name, Activity shows just that. If idle is unavailable, its time is unknown. Recent app time then reflects foreground presence. Workstations with unusual compositor setups can report no focused app without crashing the extension.

## Engineering notes

`System` provides one foreground stream to Activity and automatic profiles. `AppWatch` remains responsible for a different question (whether a configured process is running). Activity subscribes only when enabled and unpaused. No system collector is started solely for a disabled extension. Agent state arrives over a narrow in-process adapter, and SQLite uses DashHub's private worker. Report queries are bounded, cached and invalidated on writes. The renderer shares inflight requests across visible tiles. The SSE path restricts Activity automation data to loopback.

Design references: [ActivityWatch's event model](https://docs.activitywatch.net/en/latest/buckets-and-events.html), [WakaTime plug-in guide](https://wakatime.com/help/creating-plugin), and [Code Time for VS Code](https://github.com/swdotcom/swdc-vscode). Activity uses consolidated intervals like an event tracker but cannot get editor-level observations the WakaTime and Code Time editor hooks provide. Its implementation depends on DashHub's existing extension runtime, not on any of those trackers.
