---
title: Run from source
description: Run DashHub from a checkout, and work on the app without building the server again.
order: 20
---

# Run from source

The desktop app (`desktop/`, Tauri 2 in Rust) starts the Python server bundled by PyInstaller, shows its pages in a window and stays in the notification area. The server keeps running when the window closes, so the Hub stays usable.

## Running from source

You need Python 3.11, Node.js with pnpm, and Rust for the desktop app.

```powershell
cd server
python -m pip install -r requirements.txt
```

```powershell
cd web
pnpm install
pnpm build
```

```powershell
cd server
python -m dashhub
```

This starts the server alone, with its data in `data/` at the root of the repository. Open `http://127.0.0.1:<port>/app` for the first-run assistant, then the editor. The port is in `data/settings.json`. The rest of this page builds the desktop app and the installers.

```
apps/server/dashhub/           the core: web server, action engine, extension loader, casting, translations
apps/server/dashhub/builtin/   Windows, keyboard, mouse, hardware, action chains
plugins/                  one extension per folder (plugin.py, plus widget.js when it has a widget). _template/ is a starting point, _shared/ holds what several extensions use (the player, the streaming widgets)
web/                      the interface: Hub, editor and assistant (Preact, Vite, TypeScript)
desktop/                  the desktop app (Tauri): window and tray icon
packaging/                the server bundle (PyInstaller)
data/                     your data in development, created on first launch (never committed)
```

## Developing without rebuilding the server

In a development build (`cargo run` or `cargo tauri dev`), the `DASHHUB_SERVER_CMD` variable starts the server from source, in `server/`:

```sh
cd apps/desktop/src-tauri
DASHHUB_SERVER_CMD="python -m dashhub" DASHHUB_DATA=/tmp/dashhub-dev cargo run
```

In PowerShell: `$env:DASHHUB_SERVER_CMD = "python -m dashhub"` before `cargo run`. A development build never registers itself to start with the system.
