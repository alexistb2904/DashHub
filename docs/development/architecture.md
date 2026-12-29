---
title: Architecture
description: The folders of the repository, the programs they hold and how those programs talk to each other.
order: 10
---

# Architecture

## How the app and the server talk

The app starts `dashhub-server --managed --data <folder>`, with standard input and output connected to it (and no console window on Windows).

- On standard output, the server only writes announcements, one per line: `DASHHUB {"event": "ready", "port": …, "url": "http://127.0.0.1:<port>/app", "hub_url": …, "lang": "en", "autostart": true}`. `ready` arrives when it listens, and again after an in-place restart (new port). `settings` arrives when the settings change or when this PC's addresses change (an interface connects, disconnects or gets a new address). Everything else goes to `<folder>/dashhub.log`.
- On `ready`, the window loads `url`. On `ready` and `settings`, the app rebuilds the tray menu and the macOS menu bar in the language it received and turns start-at-sign-in on or off (with `--hidden`: the app then starts in the notification area, without a window).
- For the widgets on the desktop (see [Desktop widgets](../screens/desktop-widgets.md)), the server also writes `desktop` (`on`, `game`, and `windows`: the page id, the address and the place of each window, and `boxes`, where that page has widgets, even hidden ones), `desktop-shape` (the rectangles of the widgets of a page, in its own pixels, and the `ratio` to those of the monitor), `desktop-keyboard` (a text field of that page wants the keyboard) and, on Linux, `desktop-rest` (whether other windows cover that page). The app answers `desktop ok`, `desktop failed <reason>` or `desktop changed` when the monitors, the taskbar or the wallpaper may have moved.
- On standard input, the app sends `recast`, `uncast`, `quit` or one of the `desktop` lines above. If the input closes, the server stops: it never outlives the app.
- If the server stops without being asked, the app restarts it after 2 s. After three stops in a row, each less than 30 s after starting, it gives up and shows an error page with the path of the log and a Retry button.
- Quit (in the tray menu) sends `quit`, waits up to 3 s, then kills the server.
- Links to anything other than `http://127.0.0.1` or `http://localhost` open in the system browser.

## Where data lives

Settings, pages, plugin configuration, icons and the log are in the app's data folder:

- Windows: `%APPDATA%\com.dashhub.desktop\`
- macOS: `~/Library/Application Support/com.dashhub.desktop/`
- Linux: `~/.local/share/com.dashhub.desktop/`

The Microsoft Store build keeps its data in its package folder and is built by `deploy/msix/build-msix.ps1`: see [Microsoft Store package](msix.md).

The `DASHHUB_DATA` variable replaces it with another folder (handy for testing). The log is `dashhub.log` in that folder, and the tray menu's **Open the log** opens it directly.
