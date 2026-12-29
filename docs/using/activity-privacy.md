---
title: Activity storage and platform support
description: What Activity saves, for how long, who can see it, and what each system can measure.
order: 130
---

# Activity storage and platform support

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
