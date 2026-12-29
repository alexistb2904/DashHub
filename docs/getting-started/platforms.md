---
title: Platforms and minimum versions
description: What works on Windows, Linux and macOS, and the oldest browsers and Android versions a screen can use.
order: 30
---

# Platforms and minimum versions

| Feature | Windows | Linux | macOS |
| --- | --- | --- | --- |
| Hub, pages, editor, weather, API requests, Discord, AI agents | yes | yes | yes (agent/Discord integration needs testing) |
| App actions, keyboard, mouse, system sound, clipboard | yes | yes | yes, with sound device switching (Accessibility, sometimes Automation) |
| Now playing | system | MPRIS | opt-in: any app with the Now Playing helper or nowplaying-cli, else Apple Music and Spotify; media keys |
| Notifications | desktop and extensions | desktop and extensions | extensions, plus desktop once **Show the Mac's notifications** is on (Full Disk Access) |
| Batteries | Bluetooth and supported devices | UPower and supported devices | MacBook, Bluetooth devices and AirPods, game controllers, Logitech and DualSense (best effort) |
| SteelSeries | Sonar, through SteelSeries GG | Arctis headsets, through Arctis Sound Manager or directly | not supported |

On Linux, see [DashHub on Linux](linux.md). On macOS, see [DashHub on macOS](macos.md) for permissions, limitations and the validation checklist. The new native macOS backend must pass CI and manual testing before release.

A screen needs a recent browser: Chrome or Edge 95, Firefox 121, Safari 15.4 (iOS or iPadOS 15.4). The Android app needs Android 5 or later.
