---
title: How DashHub Server works
description: What DashHub Server is, what runs on it and what still runs on your PCs.
order: 10
---

# How DashHub Server works

DashHub Server is the same DashHub, running on a machine that stays on: a Raspberry Pi, a NAS, a home lab box or a small Linux server. It keeps your profiles, serves the dashboards to your screens, drives Cast and runs your automations, even when every PC is off.

It is a mode of the existing server, not a second app. The editor, the profiles, the automations, screen pairing and Cast are the ones you already know. On a PC nothing changes: "This computer" stays the default.

- [Start in 10 minutes (Pi, NAS)](quick-start.md)
- [VPS and Coolify](vps-coolify.md)
- [How it works](overview.md#hosting-and-showing)
- [Move my pages to the server](move-pages.md)
- [Reference](settings.md)

Releases and tests are described in [Release DashHub Server](../development/releasing-server.md). A French quick start is in [Démarrage rapide du serveur](quick-start-fr.md).

## Hosting and showing

These are two separate choices.

- **Where to host.** This computer (DashHub runs while the PC is on) or a DashHub server (it runs day and night).
- **Where to show.** Cast to a TV or a Nest Hub, the Android app on a phone or a tablet, any browser, or a Stream Deck. Each screen is paired either to the server or to a linked PC.

A screen paired to the server stays on day and night. A screen paired to a PC turns off with that PC. Settings, Server and Settings, Linked server say it for each screen ("Stays on", "Turns off with Office PC").

## What runs where

The server runs everything that needs no desktop session: profiles, pages, widgets, Cast, timers, feeds, sound, Home Assistant, the network extension, webhooks, schedules and automations.

What needs Windows, macOS or a signed-in desktop stays on the PC that can do it: media keys, volume, the clipboard, notifications, Discord, Voicemeeter, Steam, sleep, shutdown. Link the PC and its actions appear in the server's library under its name ("Office PC · Shut down"). The server sends the action to the PC and gets the result back.

On the server, a network extension that has no reason to run all the time sleeps until a tile, an automation or a sequence uses it, then starts by itself. Settings, Extensions marks it "asleep" or "starts when used". One an admin turned off stays off ("blocked") and a page using it does not start it. An extension a linked PC shares runs on that PC: install it on the server only for its widgets to show there. It stays off on the server, and its data keeps coming from the PC.

When a linked PC is offline, the editor says so, the action fails at once with "Office PC is offline, so the action did not run. It will not be run later.", and the action history keeps that line. Nothing is queued: a shutdown asked at noon never happens at 6 pm because the PC came back.
