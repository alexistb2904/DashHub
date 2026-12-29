---
title: Activity engineering notes
description: How Activity collects its data, and what was verified on each system.
order: 100
---

# Activity engineering notes

`System` provides one foreground stream to Activity and automatic profiles. `AppWatch` remains responsible for a different question (whether a configured process is running). Activity subscribes only when enabled and unpaused. No system collector is started solely for a disabled extension. Agent state arrives over a narrow in-process adapter, and SQLite uses DashHub's private worker. Report queries are bounded, cached and invalidated on writes. The renderer shares inflight requests across visible tiles. The SSE path restricts Activity automation data to loopback.

Design references: [ActivityWatch's event model](https://docs.activitywatch.net/en/latest/buckets-and-events.html), [WakaTime plug-in guide](https://wakatime.com/help/creating-plugin), and [Code Time for VS Code](https://github.com/swdotcom/swdc-vscode). Activity uses consolidated intervals like an event tracker but cannot get editor-level observations the WakaTime and Code Time editor hooks provide. Its implementation depends on DashHub's existing extension runtime, not on any of those trackers.

## Storage

- History lives in the extension's private `storage/activity.db`, a SQLite file limited to 10 MiB. The package limits the database pages. SQLite's WAL is a separate temporary file, truncated during maintenance. Deleting history compacts the SQLite file and clears the WAL.
- Sessions are intervals, not a row per tick. The last confirmed point is checkpointed about every 30 seconds, so a sudden power loss can lose the latest portion but doesn't create an overnight session.
- Details normally retain 90 days. Daily rollups keep about 400 days when space permits, and older history becomes monthly. Under pressure, fine detail or old rollups go first.
- Archived agent session counts are interval counts. If a filtered historical overlap can't be reconstructed reliably, it is unavailable.
- Recent timestamps are stored as epochs and split at local calendar boundaries, including daylight-saving changes. Daily and monthly bins already rolled up keep the timezone in use when built. Moving timezones doesn't retroactively relabel them.
- The project resolver uses bounded process and window information, a short walk toward a Git root and reads to Git HEAD. It does not walk the repository tree or call `git status`.

## How each system is read

| Platform | Foreground and idle |
| --- | --- |
| Windows 10 / 11 | WinEvent + existing foreground APIs, native last input, lock screen, screen saver and account switching, apps that keep the screen on, and controllers. No game injection. |
| Linux X11 | XCB/EWMH foreground window and native XScreenSaver idle. Lock/sleep additionally use existing logind signals when available. |
| KDE Wayland | DashHub's KWin bridge, window metadata varies. If supported, compositor idle notifications. |
| Sway / Hyprland | Existing compositor IPC, plus advertised Wayland idle protocol when available. V1 can respect inhibitor policies and may not see idle during games. |
| GNOME Wayland | Needs a compatible Focused Window Shell extension for foreground. Mutter idle is best effort. |
| macOS Intel / Apple Silicon | AppKit frontmost app, Quartz idle, Accessibility for title and fullscreen details where granted. The service doesn't grant itself permission. |

Workstations with unusual compositor setups can report no focused app without crashing the extension.

## What was verified

| Platform | Verification |
| --- | --- |
| Windows 10 / 11 | Native contracts tested with fixtures. Real foreground windows and last input verified. Real lock, sleep and physical controllers not verified. |
| Linux X11 | Native focus, title switch and idle reset ran on private Xvfb, full DashHub process, real browser and local test windows verified. |
| KDE Wayland | Contracts tested, actual desktop permissions/lifecycle not verified. |
| Sway / Hyprland | No real compositor session so far. |
| GNOME Wayland | No claim of support without Shell integration. No real session so far. |
| macOS Intel / Apple Silicon | Native contracts only, no physical Mac so far. |
