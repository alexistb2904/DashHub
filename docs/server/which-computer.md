---
title: Which computer a page acts on
description: How DashHub picks the computer a button controls when a server and several PCs are linked.
order: 70
---

# Which computer a page acts on

Each screen controls one computer. A PC's own screens control that PC. A screen of the server controls the computer set for it in Settings, Devices ("Controls" column), and without a choice the first linked PC, so linking a second PC moves no screen. Pick the server there for a screen that should act on the server.

Pages follow the screen by default ("The computer the screen controls" under "Acts on" in the page's panel). One page can then drive the office PC from the office tablet and the living room PC from the living room screen. A page can instead be pinned to the server or to one PC ("Always Office PC"), and a tile can be pinned apart from its page in its own panel. A pinned tile shows the computer's name as a badge in the editor's preview. These choices only show once a PC is linked.

- **What follows the computer.** The actions and levels that act on a computer (sound, microphone, media, keyboard and mouse, apps, power, brightness, the system), the extensions tied to one (Discord, Voicemeeter, Steam, games, clips, soundboard, radio, MIDI), those a linked PC shares and the server does not run, and the readings a PC shares (system, media, volume). Everything else runs where it always did: page changes, sequences, timers, API requests, and extensions such as Home Assistant.
- **Nothing falls back.** When the computer is offline, does not share its readings, or lacks the action, the tile says so ("Office PC is offline") and a press fails with that message. It never runs on another computer instead. The one exception is a tile that only shows CPU, memory or disks: it shows the server's with a "Server" badge.
- An action saved with a PC's name (`pc-<id>.windows.mute`) always goes to that PC, whatever the page says.

The Stream Deck follows the same rules.

## Profiles across machines

A profile that switches on an app follows the apps of one computer, set under "Follows the apps of", in the "More options" of "When should it open?". It only shows once a PC is linked:

- **The computer the screen controls** (default), as above.
- **A PC** or **the server**: that machine only.
- **Any PC**: every machine in sight. The latest app change wins.

While a profile an app brought up is on screen, the pages that follow the screen act on the computer running that app. When no app chose the profile, they act on the computer the screen controls. When the machine that chose a profile goes offline, the screen keeps the profile for 15 seconds, then goes back to the default profile.

## Automations

On a server, each automation shows where it starts and which computers its actions run on, and the trigger always comes from the server. In the editor of a PC, only the automations with an action of a linked PC show this. A linked PC shows whether it is online.

The reference case: at noon, the server turns off the lights through Home Assistant, then asks Office PC to shut down. If Office PC is off at noon, the lights still turn off, the automation's history says Office PC was offline, and the shutdown is not run later. If it is on, it shows a notification and shuts down after its delay unless someone cancels.

Triggers that need a desktop (keys, clicks, an app coming to the front, screen reading) are not offered on a server.
