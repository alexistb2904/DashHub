---
title: What the PC is doing
description: The PC readings automations can use, and the batteries DashHub can show.
order: 200
---

# What the PC is doing

The built-in **Computer** extension also tells automations what the PC is doing, under `windows.*` (its name on every system). Its settings are in **Editor → Extensions → Computer**.

- `windows.locked`, `windows.idle` (seconds without keyboard or mouse) and `windows.away`, true once the PC is locked or idle for longer than **Away after**.
- `windows.slept_at` and `windows.woke_at`, the time of the last sleep and wake. A `change` trigger on `windows.woke_at` runs something each time the PC wakes up.
- `windows.mic` and `windows.camera`, with the apps using them in `windows.mic_apps` and `windows.camera_apps`. Windows, Linux and macOS 14 or later name the apps using the microphone. A Mac tells when a camera is on, but not which app holds it.
- `windows.commands.<name>`, the output of your **Command sensors**, one per line like `updates = checkupdates | wc -l`. They run on this PC at the interval you pick, and only you can change the list.

It also adds actions: turn the screens back on, switch Wi-Fi or Bluetooth, and set or mute the volume of one app, also as a slider (Windows and Linux). The **App mixer** widget shows a slider and a mute button for each app playing sound, with its icon.

In its settings, **Show this PC in Home Assistant** publishes the sensors you pick to an MQTT broker, often the Mosquitto add-on, with Home Assistant's discovery, so the PC shows up as a device with its sensors and buttons. The buttons can lock the PC, put it to sleep, turn the screens off or on, or run the sequences you pick. Anyone who can publish on the broker can press them, so only pick what you would run from your phone. Taking a sensor or a button off the list removes it from Home Assistant, and the device reads as unavailable while DashHub is closed.

## Batteries

- **Bluetooth:** read from Windows. Only connected devices that report their battery show up.
- **Logitech:** read from G HUB, which needs to be running.
- **Xbox controllers:** four levels only, which is all Windows provides.
- **PS5 controllers:** read straight from the controller, over USB or Bluetooth.
