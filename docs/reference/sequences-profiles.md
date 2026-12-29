---
title: Sequences and profiles
description: How deck.json records sequences and profiles, and when a profile opens.
order: 160
---

# Sequences and profiles

## Sequences

A sequence is a named action list that any button, gesture or automation can call. Change it once and every caller follows.

```json
"sequences": [
  { "id": "s1", "name": "Go live", "actions": [ { "do": "obs.scene", "scene": "Starting" }, { "do": "flow.delay", "ms": 5000 } ] }
]
```

`flow.call` runs one: `{ "do": "flow.call", "sequence": "s1" }`. It goes through the same engine as any action, so Wait, If and Repeat work inside, and the usual depth limit applies. A sequence can call another one, but not itself, directly or through others: DashHub refuses to save a deck with such a loop. A call to a sequence that was deleted does nothing and reports that the sequence no longer exists.

In the editor, **Save as sequence** under an action list turns it into a sequence and replaces it with a call. The **Sequences** tab of the automations page lists them, with how many places call each one.

## Profiles

A profile groups pages. Screens on a profile show only its pages, and **All pages** shows everything.

```json
"profiles": [
  { "id": "p1", "name": "Stream", "icon": "video", "pages": ["home", "obs"], "apps": ["obs64.exe", "obs", "OBS.app"], "trigger": "foreground" }
]
```

**Editor → Profiles** sets the trigger for each profile.

- **When an app is in front** (`foreground`) switches while a listed app is in front, then returns to the previous selection.
- **When an app is fullscreen** (`fullscreen`) requires the app to be in front and fullscreen. It takes precedence if the app also matches a foreground profile.
- **When an app launches** (`launch`) selects the profile when a listed app starts and keeps the selection after it closes. Apps already running when DashHub starts watching establish the initial state.
- **Manual** (`manual`) leaves selection to the screen.

Automatic switching is on by default. Each screen can disable it or lock its current profile from the profile button in the side rail. A switch waits for five seconds after a touch and while a sheet or agent approval is active. Foreground changes must appear in two consecutive checks of the screen (every 0.4 seconds at the default reaction speed, from 0.25 to 3 seconds depending on the speed chosen in Settings). When the foreground is temporarily unknown, the screen keeps its current profile.

DashHub uses process or app names. The foreground name is available as `system.focus` and the fullscreen state as `system.fullscreen` when the desktop reports it. App names match with or without `.exe` and `.app`. The timer keeps counting when a profile hides its page during the current dashboard session.

| Desktop | How DashHub finds the app in front |
|---|---|
| Windows | The Win32 foreground window and its monitor bounds. Windows reports each new window in front as it happens. |
| macOS | `lsappinfo` identifies the front app. Fullscreen uses the window's Accessibility attribute and requires the applicable System Events and Accessibility permissions. |
| Linux, X11 | `xprop` reads the active window and its fullscreen state, and `xprop -spy` reports each new active window as it happens. `xdotool` supports foreground detection as a fallback. |
| Linux, KDE Plasma on Wayland | A KWin script reports the active window and its fullscreen state as they change. |
| Linux, Sway and Hyprland | `swaymsg` and `hyprctl`. Sway's window events and Hyprland's event socket report focus and fullscreen changes as they happen. |
| Linux, GNOME on Wayland | The [Focused Window D-Bus](https://github.com/flexagoon/focused-window-dbus) extension reports the foreground app. Its current response omits fullscreen. |
| Other Wayland compositors | On-launch and manual profiles are available. |

Only Windows has been tried on a real desktop so far. The others are written from each tool's documented output and still need a real test.
