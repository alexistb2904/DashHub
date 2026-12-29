---
title: Jellyfin
description: Show and control what plays on a Jellyfin server.
order: 510
---

# Jellyfin

Shows what plays on a Jellyfin server, with play/pause/next for players that allow it, and posters of one user's Continue watching and Latest additions.

1. In Jellyfin, open **Dashboard → API Keys** and add a key named DashHub. Anyone with this key can control the server, so keep it like a password.
2. In **Editor → Extensions → Jellyfin**, turn it on, enter the address you open Jellyfin at (like `http://192.168.1.10:8096` or `https://jellyfin.example.com`) and the key. DashHub saves them by itself.
3. Pick the **User** whose lists to show (or type a name).
4. Add the **Playing on Jellyfin**, **Continue watching** or **Latest additions** widget.

DashHub only talks to your Jellyfin server, and the key stays on this PC. For a server outside your home, use an address that starts with `https`, so the key can't be read on the way. Screens never see the address or the key, and view-only screens don't see who watches or on which device.
