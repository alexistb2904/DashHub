---
title: Activity
description: See your time at the PC, in games and in projects, and leave out what you don't want counted.
order: 110
---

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
