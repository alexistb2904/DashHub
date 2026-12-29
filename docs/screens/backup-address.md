---
title: Backup address for a screen
description: Let a screen switch to a second DashHub when its own computer goes offline.
order: 120
---

# Backup address for a screen

If the dashboard stays open while its host goes offline, it can switch to a second DashHub on the
same network. This also applies to the dashboard inside an active Cast session.

1. Open **Settings → Devices → Network settings** on both installations.
2. In **Backup display address**, enter the other installation's screen address (for example
   `http://192.168.1.20:8770`) and click **Save address**. Use the actual IP, scheme and port the
   screen uses on each installation. It has to be a private IPv4 address (`192.168.x.x`, `10.x.x.x`,
   `172.16.x.x` to `172.31.x.x`, or Tailscale's `100.64.x.x` to `100.127.x.x`), not a name.
   Use two different addresses, and use the same scheme on both for compatibility.
3. Allow the same display on both installations. Keep the display paired to the active Cast sender;
   on the other installation, you can allow the Cast device's IP as a browser
   with the permissions you want without making both installations Cast senders.
4. Open the dashboard once before restarting or shutting down its host.

A reachable backup does not take over while the current dashboard is working. If neither host
responds, the screen stays in standby and retries with a delay. A switch opens the other
installation's dashboard; it does not copy layout, permissions or commands. Nothing is replayed.

The network setting is the default for all paired screens. To override it, open a browser, Cast,
or Wi-Fi Companion screen in **Settings → Devices** and set **Backup address for this screen**
under **More options**. Clear that field
to use the default again. If both fields are empty, the screen has no backup. On the backup
installation, the same screen's effective address must point back to the original installation.

This needs an already loaded screen. It does not start a Cast session that has ended or open a
browser tab that has been closed. Browser and Cast security policies still apply: an HTTPS page
cannot probe an HTTP backup, and the endpoints need to be reachable from the screen itself.
This is separate from the server's fallback between linked PCs' pages.
