---
title: DashHub on macOS
description: What works on a Mac, what does not, and the permissions DashHub asks for.
order: 60
---

# DashHub on macOS

DashHub on a Mac runs the same program as on Windows and Linux. The parts written for macOS are recent and have been tested on few Macs.

## What works

- The editor, the screens, profiles, sequences, automations, extensions, the HTTP API and the access controls, as on the other systems.
- Computer actions: open and quit apps, open files and websites, run commands, sleep, lock, take a screenshot, close a window, show the desktop, shut down, restart, log out and empty the Trash. Power and Trash actions may need the Automation permission or a confirmation from macOS.
- Keyboard and mouse actions, with the Accessibility permission. Shortcuts follow your keyboard layout, AZERTY and QWERTZ included. `cmd`, `command`, `win` and `super` mean Command, and `ctrl` stays Control.
- The automation triggers **A key or a shortcut** and **A mouse button**, with the Accessibility permission too. Volume and media keys can't be triggers.
- The clipboard: text, images and files. Reading and watching it stay off until you turn them on, and view-only screens never receive the content.
- Sound: volume, mute, microphone mute and switching the sound device.
- What's playing, once you turn on the Now Playing extension. By default it reads Apple Music and Spotify. **Read Now Playing from every app** in its settings covers the others, browsers included.
- Batteries: the MacBook, Magic Mouse, Keyboard and Trackpad, AirPods and other Bluetooth headphones, game controllers, Logitech G HUB and DualSense. For AirPods, the lowest bud is shown and the case is left out.
- CPU, memory, disk, network, swap, temperatures and fan speeds. The GPU load shows when its driver gives it.
- Notifications: DashHub's own banners and, once **Show the Mac's notifications** is on and DashHub has Full Disk Access, the ones of the Mac. A tap can open the app that sent them.
- The soundboard, with MP3, WAV, AAC, M4A and FLAC files. OGG and Opus don't play. To let the apps that record your microphone hear the sounds, use a loopback device such as BlackHole as the input: that is what **The PC's default microphone** means on a Mac.
- The radio, with no player to install.
- The microphone and camera sensors. On macOS 14 and later they name the apps that record audio. macOS only says that a camera is on, not which app uses it.
- Brightness of built-in screens, Apple displays, and external screens on Apple silicon. External screens on an Intel Mac need the Homebrew `brightness` command.
- Bluetooth on and off, **Run as administrator** (macOS asks for the password each time) and **Lock**.
- The presentation remote, with the slide number and speaker notes of Keynote and PowerPoint. macOS asks once for Automation.
- The games GOG Galaxy installed, in the game library.
- With no language set, DashHub follows the preferred languages of the Mac.

[macOS internals](../development/macos-internals.md) explains how each of these works.

## Not available on macOS

- SteelSeries Sonar and Voicemeeter: both are Windows-only programs with Windows-only APIs. The Linux Arctis mixer is also left out.
- Wallpaper Engine: it does not exist on macOS, so the extension does not load there.
- **Keep a window on top**: macOS doesn't let an app keep another app's window on top.
- Volume per app: macOS doesn't let one app set another app's volume.
- Hibernate: macOS chooses on its own when to hibernate, and changing that needs root.

## Permissions

On first launch, the assistant explains the main permissions and links to the right pane of System Settings. To see this guide again, open **Editor → Settings → Help** and click **Review permissions** under **macOS permissions**. Your layout stays. Grant only what the features you use need:

- Local Network: device discovery and Cast.
- Accessibility: keyboard and mouse events, media keys, moving windows and restoring layouts, some other window actions and the keyboard and mouse triggers. If a trigger still reports that DashHub cannot listen, also allow DashHub under Input Monitoring.
- Automation: Apple Music/Spotify and System Events/Finder commands, when macOS asks.
- Screen & System Audio Recording: lets Dynamic lyrics react to local playback on macOS 13 or later. Restart DashHub after granting it. Timed lyrics still drive the animation without it.
- The same permission for the **Sound visualizer**, which hears nothing without it. Add Microphone if you want it to follow one. It still needs testing on real Macs.
- The same permission, and Microphone if you add one, for the **Clips** extension. The recorder is a separate program, `dashhub-clip`. It still needs testing on real Macs.
- Full Disk Access: only for **Show the Mac's notifications**.
- Bluetooth: when DashHub switches Bluetooth, or when you turn on the Bluetooth connection for an Android device. That connection still needs testing on a real Mac.

macOS may name DashHub or its bundled server when it asks. The app never grants itself access. A denied permission produces an error and the action is not run.

macOS builds are signed ad hoc for now, so macOS treats each update as a new app. If the keyboard and mouse actions stop working after an update, remove DashHub from **System Settings → Privacy & Security → Accessibility** and add it again.
