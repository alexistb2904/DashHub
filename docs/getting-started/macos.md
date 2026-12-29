---
title: DashHub on macOS
description: What works on a Mac, what does not, and the permissions DashHub asks for.
order: 60
---

# DashHub on macOS

The macOS backend runs the same Python server as Windows and Linux. The native parts are new and have only run in CI and on a few Macs: check the CI jobs and the checklist below before publishing a release.

## What works

- Editor, hub, profiles, sequences, automations, extensions, HTTP API and network access controls are shared with Windows and Linux.
- Computer actions keep the `windows.*` IDs: app picker and icons, open/quit apps, open files and websites, user-level commands, volume and mute, microphone mute, sound device switching, screen sleep, sleep, lock, screenshot shortcut, close window, show desktop, Activity Monitor, Finder, System Settings, shut down/restart/log out and empty Trash. Power and Trash actions may need Automation permission or an OS confirmation.
- Keyboard and mouse actions post Quartz events and need Accessibility. `cmd`, `command`, `win` and `super` mean Command; `ctrl` stays Control. Shortcuts follow the active keyboard layout (TIS/UCKeyTranslate), AZERTY and QWERTZ included; with no Unicode layout, ANSI key codes are used. IMEs, unusual layouts and physical keyboards need manual testing. Text is typed as Unicode events.
- Keyboard and mouse triggers (**A shortcut is pressed**, **A mouse button is clicked**) use a listen-only event tap, created only when Accessibility is granted so macOS shows no prompt of its own. Volume and media keys cannot be triggers. Not run on a Mac yet.
- Clipboard: text, images and file URLs through NSPasteboard. Reading and watching stay opt-in; view-only screens never receive the content.
- Batteries: the MacBook battery, Bluetooth HID devices that report a level in IORegistry (Magic Mouse, Keyboard, Trackpad), AirPods and other headphones listed by `system_profiler SPBluetoothDataType` (read at most once a minute, in the background; the lowest bud is shown, the case is left out), game controllers through Apple's GameController framework, Logitech G HUB and DualSense over HID (both need device testing).
- System metrics: CPU, memory, disk, network and swap. GPU load comes from IORegistry performance counters when the driver publishes them; shared GPU memory is shown as such and no dedicated VRAM figure is made up. CPU and GPU temperatures come from the SMC (see below).
- Notifications show DashHub's own banners and, once **Show the Mac's notifications** is on and DashHub has Full Disk Access, the Mac's own ones. They are read from Notification Center's database, read-only, only when the database file changes, and a tap can open the app that sent them.
- Sleep and wake use NSWorkspace notifications to recover Cast, and a shutdown counts as sleep, as on Linux. Discord IPC discovery searches the macOS temporary folders.
- The soundboard plays through AVFoundation, loaded from the system at run time. **The PC's microphone** means the default input when it is also an output, as a loopback device such as BlackHole is, so the apps that record it hear the sound. Any other output can be picked by name. MP3, WAV, AAC, M4A and FLAC play, OGG and Opus don't.
- The radio streams through AVFoundation too, so no player has to be installed. AVPlayer only moves forward while the main run loop turns, which the server does a few times a second while a station plays.
- The microphone and camera sensors name the apps recording audio, from CoreAudio's process list on macOS 14 and later (a helper process counts as the app it works for, so a browser call shows the browser). macOS doesn't say which app holds a camera, only that one is on, through CoreMediaIO. During a call, the meetings extension takes a camera that is on as the call's. Neither reading needs the microphone or camera permission.
- Brightness drives built-in screens and Apple displays through Apple's own DisplayServices, and external screens on Apple silicon over DDC/CI through the display controller's I2C service, with no extra tool. External screens on an Intel Mac still need the Homebrew `brightness` command.
- Fan speeds come from the SMC (`FNum` and `F<n>Ac`), as `system.fan_rpm`, for automations.
- Bluetooth turns on and off through the same IOBluetooth switch System Settings uses. `blueutil` is only a fallback.
- **Run as administrator** asks for the password through macOS's own prompt each time the command runs. **Lock** locks the screen at once, without sending a shortcut.
- Media keys from the keyboard extension work without the music extension, except stop, which has no Mac key.
- The presentation remote reads the slide number and speaker notes of Keynote and PowerPoint slide shows through Apple events, in the server's own process and only while the app runs. macOS asks once for Automation.
- The game library lists the games GOG Galaxy installed, from Galaxy's own database, and starts their app.
- With no language set, DashHub follows the Mac's preferred languages, also when it starts from the Finder.

## Not available on macOS

- SteelSeries Sonar and Voicemeeter: both are Windows-only programs with Windows-only APIs. The Linux Arctis mixer is also left out.
- Wallpaper Engine: it does not exist on macOS, so the extension does not load there.
- **Keep a window on top**: macOS doesn't let an app keep another app's window on top.
- Per-app volume: macOS has no per-app volume API. It needs either Core Audio process taps (macOS 14.2 and later), which means a dedicated audio engine with device switching and safe restoration, or a virtual audio driver. Both are large projects; neither is started, and none should ship without an explicit opt-in and real-device testing. FineTune (process taps) and Background Music (driver) are reference designs, not dependencies.
- Claude account usage when the credentials live only in the Keychain: DashHub does not read the Keychain.
- Hibernate: macOS chooses on its own when to hibernate, and changing that needs root.

## Permissions

On first launch the macOS onboarding step explains each permission, requests Accessibility explicitly and can request Music/Spotify Automation while the target app is open. It checks Accessibility for real and links to the System Settings panes. Network access is checked in the screen discovery step, not inferred from the TCC database. Reopen the guide from Editor > Settings > macOS permissions; your layout stays. Grant only what the features you use need:

- Local Network: device discovery and Cast.
- Accessibility: keyboard and mouse events, media keys, moving windows and restoring layouts, some other window actions and the keyboard and mouse triggers. If a trigger still reports that DashHub cannot listen, also allow DashHub under Input Monitoring.
- Automation: Apple Music/Spotify and System Events/Finder commands, when macOS asks.
- Screen & System Audio Recording: lets Dynamic lyrics react to local playback on macOS 13 or later. Restart DashHub after granting it. Timed lyrics still drive the animation without it.
- The same permission, and Microphone if you add one, for the **Clips** extension. The recorder is a separate program, `dashhub-clip`, written with ScreenCaptureKit and VideoToolbox. It has been compiled for both architectures but still needs testing on real Macs.
- Full Disk Access: only for **Show the Mac's notifications**.
- Bluetooth: when DashHub switches Bluetooth, or when you turn on the Bluetooth connection for an Android device. That connection goes through IOBluetooth in a separate process, and still needs testing on a real Mac.

DashHub or its bundled server may appear as the requesting process. The app never modifies TCC, grants itself access or asks for sudo. A denied permission produces an error and the action is not run.

macOS builds are signed ad hoc for now, so macOS treats each update as a new app. If the keyboard and mouse actions stop working after an update, remove DashHub from **System Settings → Privacy & Security → Accessibility** and add it again.
