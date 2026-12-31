---
title: Architecture
description: The folders of the repository, the programs they hold and how those programs talk to each other.
order: 10
---

# Architecture

DashHub is several programs in one repository. The server is the center: it reads the computer and the apps, runs the actions and serves the pages. Everything else shows those pages, starts the server or publishes it.

## The folders

| Folder | What it holds |
| --- | --- |
| `apps/server/` | The server, in Python: the web server, the actions, the extensions, casting and translations. Its tests are in `tests/`, by area, and its measurements in `benchmarks/` |
| `apps/ui/` | What the browser shows: the Hub, the editor and the setup assistant (Preact, Vite, TypeScript) |
| `apps/desktop/` | The desktop app (Tauri 2, Rust): the window, the tray icon, updates and the widgets on the desktop |
| `apps/android/` | DashHub Companion, the Android app (Kotlin) |
| `apps/android-legacy/` | DashHub Viewer, the app for Android 2.3 to 4.4 |
| `apps/website/` | The website and the marketplace (React Router, PostgreSQL) |
| `plugins/` | The built-in extensions, one folder each. `_template/` is a starting point, `_shared/` holds what several of them use |
| `engines/` | Programs the server runs beside itself: `clip` records the screen (Rust), `ocr` reads text on it (Python, a separate download) |
| `tools/` | Scripts for this repository: `bundle` packs the server, `checks` runs the tests, `local-install` installs your own build, `release` helps to sign it, `flamegraph.py` [shows what is slow](running-from-source.md#find-what-is-slow) |
| `deploy/` | How DashHub is hosted and packaged: `docker`, `linux` (systemd and udev), `msix` (Microsoft Store) |
| `examples/` | Small working examples: extensions, themes, profiles, webhooks |
| `docs/` | These pages |
| `packaging/` | Copies of a few files at the addresses people already use. Nothing new goes there |

`install`, `uninstall`, `Dockerfile` and the Compose files stay at the root, because people download them by their address. `start.sh` and `start.ps1` run everything from source.

## How the programs talk

| From | To | How |
| --- | --- | --- |
| A screen or the editor | The server | HTTP. The page listens to `/api/events`, a stream of server-sent events, and sends a press to `/api/press/<item>`, or to `/api/do/<item>` when a widget runs an action of its extension |
| The desktop app | The server | It starts it and talks over standard input and output, see [below](#how-the-app-and-the-server-talk) |
| DashHub Companion | The server | HTTP under `/api/companion/`, over Wi-Fi, a USB cable (ADB) or Bluetooth |
| A PC | A DashHub server it is linked to | A WebSocket over HTTPS, opened by the PC, see [Link a PC](../server/link-a-pc.md) |
| The server | A Cast display | Google Cast. The display then opens the page like any other screen |
| The server | The programs of `engines/` | It starts them and talks over standard input and output |
| Another program | The server | [Webhooks](../using/webhooks.md) |
| The app | The website | HTTPS under `/api/v1/`, for updates and the marketplace |

An extension runs inside the server: `plugin.py` in Python, and `widget.js` in the page. See [Write your first extension](../extensions/first-extension.md). A bundled extension that is off until someone turns it on (`opt_in`) is loaded at start for its description, then its code leaves the memory until it is needed: `extensions/asleep.py`.

## The server

`apps/server/dashhub/`:

| Package | What it does |
| --- | --- |
| `api.py` | What an extension imports. Public: a change here can break published extensions |
| `web.py`, `routes/` | The web application and its HTTP routes |
| `core/` | Settings and paths, translations, storage, conditions, updates |
| `extensions/` | Finds, loads and runs the extensions, and installs them from the marketplace |
| `toolkit/` | Ready-made parts, mostly for extensions: lists to manage, the addresses a key may be sent to, MQTT, music apps, a guided setup, screenshots, MIDI and OSC surfaces, streaming programs, a virtual camera |
| `builtin/` | The actions and readings that need no extension: the system, sound, inputs, power, brightness, timers, action chains |
| `dashboard/` | The pages: `deck.json`, tiles, profiles, themes, ready-made pages |
| `automation/` | Automations, shortcuts and the macro recorder |
| `ai/` | The assistant, dictation, and the tools an AI uses to edit pages |
| `media/` | Photos, videos, fonts and sound |
| `displays/` | The screens: allowed devices, Cast, the backup address, old tablets |
| `mobile/` | The Android app: pairing, USB, Bluetooth, the hotspot |
| `stream_deck/` | Stream Deck, and the drawing of its keys |
| `screen_vision/` | Reads values on the screen |
| `hosting/` | DashHub Server: the link with PCs, rights, certificates, the editor's password |
| `platform/` | This computer: common code, then `windows/`, `linux/`, `macos/` and `pc/` |
| `assets/`, `locales/` | Files the server ships, and its texts |

Before these packages existed, most modules were directly in `dashhub`. Installed extensions still import some of those names, such as `dashhub.i18n`, so `_old_names.py` maps each one to its new place. These names are permanent. When you move a module, add its old name there. In new code, use the new name.

## The interface

`apps/ui/src/`:

| Folder | What it holds |
| --- | --- |
| `entries/` | One file per page: the Hub, the editor, the setup, the desktop widgets |
| `core/` | What every page uses: the live state, translations, the theme, icons, the widget registry. `core/layout/` places items on a page |
| `hub/` | What a screen shows: the pages, what shows when the PC can't be reached, the screensaver |
| `widgets/` | The core widgets |
| `editor/` | The editor, one folder per feature: `library`, `fields`, `extensions`, `automations`, `themes`, `settings` and so on |
| `setup/` | The setup assistant |
| `i18n/` | The texts: one folder per language, one file per area |
| `styles/` | The style sheets |

The widgets of an extension are not here: they are in its `widget.js`, which uses `window.DashHub`. That object is public, like `api.py`. [The widget API](../reference/widget-api.md) lists what it gives.

## The website

`apps/website/`:

| Folder | What it holds |
| --- | --- |
| `app/routes/`, `app/routes.ts` | One file per page or address |
| `app/components/`, `app/styles/` | What the pages are made of |
| `app/content/`, `app/locales/` | What the pages say |
| `server/` | What runs on the server only, by subject. `server/db/` holds the tables |
| `drizzle/` | The database migrations |
| `demo/` | The real Hub and editor on made-up data, for the landing page |
| `tests/` | The tests |

Its [README](https://github.com/alexistb2904/DashHub/blob/main/apps/website/README.md) explains how to run and deploy it.

## How the app and the server talk

The app starts `dashhub-server --managed --data <folder>`, with standard input and output connected to it (and no console window on Windows).

- On standard output, the server writes announcements, one per line: `DASHHUB {"event": "ready", "port": …, "url": "http://127.0.0.1:<port>/app", "hub_url": …, "lang": "en", "autostart": true}`, with the texts of the tray menu and the Cast devices. `ready` arrives when it listens, and again after an in-place restart (new port). `settings` arrives when the settings change or when this PC's addresses change (an interface connects, disconnects or gets a new address). `update` asks the app to check for an update, install it or change the automatic checks. Everything else goes to `<folder>/dashhub.log`.
- On `ready`, the window loads `url`. On `ready` and `settings`, the app rebuilds the tray menu and the macOS menu bar in the language it received and turns start-at-sign-in on or off (with `--hidden`: the app then starts in the notification area, without a window).
- For the widgets on the desktop (see [Desktop widgets](../screens/desktop-widgets.md)), the server also writes `desktop` (`on`, `game`, and `windows`: the page id, the address and the place of each window, and `boxes`, where that page has widgets, even hidden ones), `desktop-shape` (the rectangles of the widgets of a page, in its own pixels, those among them that let clicks `through`, and the `ratio` to those of the monitor), `desktop-keyboard` (a text field of that page wants the keyboard) and, on Linux, `desktop-rest` (whether other windows cover that page). The app answers `desktop ok`, `desktop failed <reason>` or `desktop changed` when the monitors, the taskbar or the wallpaper may have moved.
- On standard input, the app sends `recast` or `uncast` (with the address of a display, or without it for all of them), `update <json>` with the state of the updates, `quit`, or one of the `desktop` lines above. If the input closes, the server stops: it never outlives the app.
- If the server stops without being asked, the app restarts it after 2 s. After three stops in a row, the last two less than 30 s after starting, it gives up and shows an error page with the path of the log and a Retry button.
- Quit (in the tray menu) sends `quit`, waits up to 3 s, then kills the server.
- Links to anything other than `http://127.0.0.1` or `http://localhost` open in the system browser.

## Where data lives

Settings, pages, plugin configuration, icons and the log are in the app's data folder:

- Windows: `%APPDATA%\com.dashhub.desktop\`
- macOS: `~/Library/Application Support/com.dashhub.desktop/`
- Linux: `~/.local/share/com.dashhub.desktop/`

The Microsoft Store build keeps its data in its package folder and is built by `deploy/msix/build-msix.ps1`: see [Microsoft Store package](msix.md).

The `DASHHUB_DATA` variable replaces it with another folder (handy for testing). The log is `dashhub.log` in that folder, and the tray menu's **Open the log** opens it directly.
