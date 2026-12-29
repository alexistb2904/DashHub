---
title: Activity
description: See your time at the PC, in games and in projects, and leave out what you don't want counted.
order: 110
---

# Activity

Activity shows how long you use your apps, games and projects on the computer running DashHub. It is **off by default**. It needs no editor plug-in, no change to your games and no account. It keeps counting with the editor closed and with no screen connected, and stops when DashHub stops.

## Set it up

1. Open **Extensions → Activity** and turn it on.
2. In the widget library, open **Activity** and add a widget. It shows your data right away.
3. To show something else, pick another **Report** in the widget settings. Reports are grouped under General, Development and AI, and Gaming.

The [catalogue](editor.md#ready-made-pages-and-profiles) also has ready-made pages with these widgets, such as the ones for screen time and coding.

The Activity page in **Extensions** shows your time at the PC, the time away, the lines changed by AI and your top apps and projects. The current week, month or year is still going on, so its total is not final. There you can also:

- stop the recording for a while with **Pause for an hour**. Pause and Resume also exist as actions for a key on your screens.
- export or delete your history under **Export or erase history**.

## Choose how much it collects

| Level | What's collected |
| --- | --- |
| Essential | Foreground apps, categories, game classification, active and idle time where supported. |
| Standard | Essential, plus editor, project, language, Git branch when known, and signals from Agents when it is on. |
| Advanced | Standard, and can remember file **names** by enabling the separate setting. No recursive project or file-content history. |

To put an app in a category, write `app=category` in **App categories**, for example `*Notion*=study` or `Firefox=research`. You can define your own categories. Productivity stays empty until you pick categories.

## Time at the PC

Every minute of the day goes into one of these, and together they add up to the time since midnight:

| Shown as | Meaning |
| --- | --- |
| Time at the PC | You used the keyboard, the mouse or a controller recently, or a video or a call was playing. |
| Time away | Nothing was touched for longer than **Count as idle after (seconds)** (five minutes at the start), the PC was locked, the screen saver was on, another account was in use, or the PC was asleep. |
| Not tracked | DashHub was closed, Activity was off or paused, or the system could not tell. |

- Once you count as away, the time goes back to your last key press or click. Those minutes are not counted as time at the PC.
- A film or a call keeps you at the PC for up to three hours without touching anything. A browser, a video player, a chat app or a game has to be in front, and Windows has to be keeping the screen on for it. You can turn this off with **Count films and calls as time at the PC**. It works on Windows only.
- **First seen at** and **left at** give the first and last moments you were at the PC that day. If you were already there at midnight, the day starts with **Since yesterday**.
- A break is five minutes or more away between those two moments. A session is the time between two breaks, whatever apps you used.
- When DashHub restarts, the minutes it was closed show as not tracked. They are never guessed.
- In the year view, days older than your detailed history count each app change as a session, so that number is higher than it should be.

## Games

Game time is the time a game is in front, not the time it stays open in the background. The overlay of Steam, the Xbox Game Bar or a similar tool does not end it. Switching to another window does.

DashHub recognizes the games of the launchers it knows (Steam, Epic, GOG, Xbox, Battle.net, Riot, EA, Ubisoft, Amazon, itch and Rockstar), the games you added yourself, Minecraft Java and Bedrock, and the games Windows itself has registered. An unknown app is not treated as a game only because it is fullscreen. If a game is missed, add it in App categories, for example `MyGame.exe=gaming`.

Playing with a controller, a wheel or a flight stick counts as being at the PC while a game is in front. This works on Windows. On other systems, a long session without the keyboard or the mouse can count as time away.

## Projects and languages

DashHub finds the project and the language from the editor in front: its window title, its folder and the Git branch when there is one. It does not go through your files.

It recognizes VS Code and the editors built on it, JetBrains IDEs, Visual Studio, Xcode, Eclipse, Zed, Sublime Text, Notepad++, Kate, terminal editors, Unity, Unreal, Godot and Roblox Studio.

- An open editor counts as time in the project, even if you don't type.
- The project can stay empty when the editor hides its title, or for an unsaved file or a remote folder.
- Some systems don't give the project or the file name for every editor.

## Don't count

**Don't count** in the Activity settings holds everything you want left out. Pick apps, games, projects, websites, categories or agents from the list, or type a name. `Work-*` covers every name that starts with Work-. You can also leave out a whole kind of activity: all games, all work by AI agents, the lines changed by AI, the time away or the file names.

On the Activity page, each app and project has a **Don't count** button. You can undo it on the spot, and erase what was already recorded. Without that, the earlier history stays.

By default, the time in something you left out still counts as time at the PC, with no name, category or project, so the day still adds up. To leave out the time as well, set **Time in what you don't count** to **Don't record it at all**. That time then shows as not tracked.

Websites are recognized from the window title while the browser is in front. If your browser is not recognized, add it in App categories, for example `mybrowser=navigation`. The title is checked and then forgotten. A site that does not put its name in the title can't be recognized.

## Widgets and automations

The library shows the most useful reports as ready-made items. There are 55 reports in all. In **Activity report**, the **Report** setting changes to any of them, except what is in front now, which is in **Current activity**, and the timeline of the day, which has its own widget. Filters, periods, goals and chart styles are in the widget settings too. Previews in the editor say when they show example data.

Automations use DashHub's **A condition is met** and **A value changes** triggers. These variables are available in the editor:

| Path | Example |
| --- | --- |
| `activity.active_seconds`, `activity.coding_seconds`, `activity.gaming_seconds`, `activity.ai_seconds` | Daily time rises past a threshold (in seconds). |
| `activity.app_seconds.<app>` | Daily foreground time for one app. The current app appears in the variable picker. App names in custom paths can use percent encoding, e.g. a period is `%2E`. |
| `activity.daily_goal`, `activity.weekly_goal` | A configured goal becomes true. |
| `activity.focus_session`, `activity.session_seconds` | A manual focus session starts/ends, or a foreground session runs long. |
| `activity.category`, `activity.project`, `activity.idle_return` | A category changes, a project changes, or the return-from-idle counter changes. |

A condition starts the automation when it becomes true, not again while it stays true. A value refreshes every ten seconds at most, so don't use these for something that must happen on the second.

Activity also has actions to pause for a chosen time, resume, start focus and end focus. A focus session is counted apart from your time at the PC, so nothing is counted twice.
