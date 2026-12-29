---
title: Release DashHub Server
description: Tag a version of DashHub Server, and what was tested.
order: 50
---

# Release DashHub Server

For people who build and release DashHub Server. To install and use it, see [How DashHub Server works](../server/overview.md).

## Releasing a server version

1. Set the new number in `apps/server/VERSION`.
2. Push a tag with the same number: `git tag server-v<version> && git push origin server-v<version>`.
3. `.github/workflows/server.yml` tests the server, builds the image for amd64 and arm64, pushes `ghcr.io/<owner>/dashhub-server` as the full version, as its first two numbers and as `latest`, then publishes a GitHub release `server-v<version>`. That release is never marked as the latest one, so the desktop apps keep finding their own updates.

The first time, make the `dashhub-server` package public in its own settings (on GitHub, open the package, then **Package settings**), so hosts can pull it without signing in. Extensions from the marketplace are still matched against the engine's version (`apps/desktop/src-tauri/tauri.conf.json`), the same as the desktop apps.

## What was tested, and how

Automated, on every push to `main` or a `feat/` branch and every pull request that touches the server (`.github/workflows/server.yml`):

- `apps/server/tests/hosting/test_hosting.py` starts a real server process and a real PC process on one Linux machine. It covers a headless start, the setup code, the sign-in page in the browser's language before the setup, HTTPS only, loopback not trusted, the access page (the editor's address and the real address to allow, never "loopback"), profile import, a screen and a Cast entry, starting and stopping Cast from the editor API, pairing with a wrong fingerprint and a reused code, a remote action, refused actions, a linked PC showing the server's pages (a press relayed to the server, the server's readings back on the PC, the PC's own actions kept local, a device kept from controlling a PC, the rights the server gives each PC, a rule on a PC's own screen that the server's editor cannot change, switching back to the PC's own pages), the delayed shutdown and its cancel, restarting the server, persistence and reconnection, the Home Assistant reference case with the PC offline (against a simulated Home Assistant), the local mode unchanged, revocation, and closing every session. `test_linked_pages.py`, beside it, also checks that linking keeps the PC's pages while the server's pages are empty, and that no other PC can set a rule on a PC's own screen.
- `deploy/docker/smoke.sh` builds the image and checks it starts with no screen as a non-root user, keeps the editor behind HTTPS and a password, stops in seconds, and keeps its session and certificate across a restart.

On Windows, run the end-to-end part with `DASHHUB_HOSTING_E2E=1` and the server's own virtual environment, in Git Bash:

```sh
cd apps/server
DASHHUB_HOSTING_E2E=1 .venv/Scripts/python.exe tests/hosting/test_hosting.py
```

Simulated, not real hardware: the TV and the Cast session (the tests check the editor's Cast commands and the server's state, not a picture on a TV), Home Assistant (a fake server speaking its API), the PC's shutdown (`DASHHUB_LINK_DRY_POWER=1` records it instead of shutting down), and the PC itself (a Linux process, not Windows).

Needs real hardware: a Stream Deck or a Nest Hub paired to a linked Windows PC and showing the server's pages, discovering and casting to a real Chromecast or Nest Hub from Docker with host networking, the Android app against a server, a real Windows PC shutting down from a server automation and its notification, a Stream Deck passed to the container, and arm64 boards such as a Raspberry Pi.
