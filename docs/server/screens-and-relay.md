---
title: Screens of a linked PC and the relay
description: Choose which pages the screens of a linked PC show, and how they reach the server.
order: 60
---

# Screens of a linked PC and the relay

In DashHub on the PC, Settings, Linked server, "Pages on this PC's screens" chooses what its screens show: once for every screen ("By default", which also applies to DashHub's own window on the PC), then for each screen on its own, so a tablet can show the server's pages while the Stream Deck keeps the PC's.

- **The server's pages.** The PC is the relay. A press runs on the server, except what only this PC can do (its media keys, volume, apps, its own extensions), which runs on the PC. Going to a page, notifications on the screens, pauses and the logic of a sequence stay on the screen as usual. The server sends its readings, so the widgets show the server's lights, timers and linked PCs. The PC keeps the server's pages while it is away from it and shows them again at the next start.
- **This PC's pages.** The pages made on the PC, as before linking it. They are kept untouched while the server's pages show, and come back as they were.

The PC's own automations keep running on the PC in both cases. On the PC's pages, an action runs on the PC, unless only the server has it.

A PC only works for its server while someone looks. It shares its readings while a screen of the server or of a linked PC is open, and the server sends its own readings to a PC only while a screen of that PC is open.
