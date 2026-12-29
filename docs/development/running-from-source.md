---
title: Run from source
description: Run DashHub from a checkout, and work on the app without building the server again.
order: 20
---

# Run from source

## With one command

You need Python 3.11 and Node.js with pnpm.

```sh
./start.sh        # .\start.ps1 on Windows
```

It creates the Python environment in `apps/server/.venv`, installs what is missing, then starts the server and the web app:

- the Hub is at `http://localhost:5173/`, the editor at `http://localhost:5173/edit.html`
- a change in `apps/ui` shows at once
- a change in the Python code of `apps/server/dashhub` or `plugins` restarts the server
- Ctrl+C stops both

If your checkout is older than the `apps/` folder, the first start after `git pull` offers to move your local files to the new folders. [Move to the new folders](../server/migrate-folders.md#source-checkout) explains it.

## Step by step

```sh
python -m venv apps/server/.venv
apps/server/.venv/bin/python -m pip install -r apps/server/requirements.txt    # apps\server\.venv\Scripts\python on Windows
pnpm --dir apps/ui install
pnpm --dir apps/ui build
cd apps/server
.venv/bin/python -m dashhub
```

This starts the server alone, with the interface you built. Open `http://127.0.0.1:<port>/app` for the setup assistant, then the editor. The port is in `data/settings.json`.

Your data is in `data/` at the root of the repository, created on first launch and never committed. `DASHHUB_DATA` puts it elsewhere.

[Architecture](architecture.md) says what each folder holds. [Contributing](https://github.com/alexistb2904/DashHub/blob/main/CONTRIBUTING.md) says how to test a change.

## The desktop app without rebuilding the server

You also need Rust, see [Build the desktop app](building-desktop.md#requirements). In a development build (`cargo run` or `cargo tauri dev`), the `DASHHUB_SERVER_CMD` variable starts the server from source, in `apps/server/`:

```sh
cd apps/desktop/src-tauri
DASHHUB_SERVER_CMD="$PWD/../../server/.venv/bin/python -m dashhub" DASHHUB_DATA=/tmp/dashhub-dev cargo run
```

The path of the repository must not contain a space. In PowerShell, activate the environment first, then set the variable: `..\..\server\.venv\Scripts\Activate.ps1`, then `$env:DASHHUB_SERVER_CMD = "python -m dashhub"`, then `cargo run`. A development build never registers itself to start with the system.
