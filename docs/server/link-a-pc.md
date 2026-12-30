---
title: Link a PC
description: Link a PC to the server, choose what its screens show, and edit the server's pages from it.
order: 50
---

# Link a PC

## Link it

1. In the server's editor, open Settings, Server, then "Link a PC". Choose what this PC may do with the server, then "Create the link" and copy it.
2. On the PC, open DashHub, Settings, Linked server. Choose "DashHub server", paste the link, give the PC a name, choose what the server may do there ("Recommended" is selected) and press "Link this PC".
3. DashHub then asks what the PC's screens show. If the server is empty, they keep the PC's pages and DashHub offers to copy them to the server. If the server already has pages, you choose between keeping the PC's pages and showing the server's.

Both sides have their rights from the first second, and both can change them later. The server's name, shown on every linked PC, can be changed in Settings, Server.

## Choose what the PC's screens show

In DashHub on the PC, Settings, Linked server, "Pages on this PC's screens" chooses what its screens show, "Server" or "This PC": "By default" applies to every screen without a choice of its own and to DashHub's window on the PC. The "Pages" column of Settings, Devices sets one screen apart, so a tablet can show the server's pages while the Stream Deck keeps the PC's.

- **The server's pages.** The PC stands between its screens and the server: it shows the pages, and passes the presses on (it is their "relay"). A press runs on the server, except what only this PC can do (its media keys, volume, apps, its own extensions), which runs on the PC. Going to a page, notifications on the screens, pauses and the logic of a sequence stay on the screen as usual. The server sends its readings, so the widgets show the server's lights, timers and linked PCs. The PC keeps the server's pages while it is away from it and shows them again at the next start.
- **This PC's pages.** The pages made on the PC, as before linking it. They are kept untouched while the server's pages show, and come back as they were.

The PC's own automations keep running on the PC in both cases. On the PC's pages, an action runs on the PC, unless only the server has it.

A PC only works for its server while something needs it. It shares its readings while a screen of the server or of a linked PC is open, or while an active automation on the server or another linked PC reads one of them. The server sends its own readings to a PC while a screen of that PC is open, or while one of that PC's active automations reads one of them.

## Edit the server's pages from a PC

When the server gives the PC "Edit the server's pages", the editor on the PC shows a switch next to the DashHub name: "This PC" or the server's name. Picking the server opens its pages in the same editor, with a note that says so. Each change is saved on the server and reaches every screen that shows its pages. An action only this PC can run (its volume, its apps) is saved under the PC's name, so the server's screens run it on this PC too.

Every open editor, on the server or on a PC, shows the changes saved elsewhere as soon as it has nothing left to save. When two editors save over each other, the second one is told the pages changed elsewhere and chooses between reloading and keeping its own version.
