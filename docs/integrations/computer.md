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

It also adds actions: turn the screens back on, switch Wi-Fi or Bluetooth, and set or mute the volume of one app, also as a slider (Windows and Linux). On a Mac, the Bluetooth switch works as is. If macOS refuses it, DashHub uses `blueutil` (`brew install blueutil`) when it is installed. On a Mac, **Run an Apple shortcut** starts any shortcut of the Shortcuts app, so a button can control your HomeKit home or turn on a Focus. The **App mixer** widget shows a slider and a mute button for each app playing sound, with its icon. It works on Windows and Linux, because macOS doesn't let one app set another app's volume.

In its settings, **Show this PC in Home Assistant** publishes the sensors you pick to an MQTT broker, often the Mosquitto add-on, with Home Assistant's discovery, so the PC shows up as a device with its sensors and buttons. The buttons can lock the PC, put it to sleep, turn the screens off or on, or run the sequences you pick. Anyone who can publish on the broker can press them, so only pick what you would run from your phone. Taking a sensor or a button off the list removes it from Home Assistant, and the device reads as unavailable while DashHub is closed.

## Processor, memory, disk and battery readings

The Hardware extension only reads what a widget, an automation or the open editor uses, and an enabled automation that reads `system.*` keeps it reading with no screen connected. The values you send to Home Assistant also stay up to date with no screen.

| Path | Value |
| --- | --- |
| `system.top_cpu`, `system.top_ram` | The 10 busiest apps by CPU or by memory, grouped by name: `name`, `cpu` (% of the whole PC), `ram_mb`, `count`. `system.top_cpu.0.name` is the busiest one. Read every 3 seconds. |
| `system.cores_load`, `system.core_max` | Load of each core and of the busiest one, in %. |
| `system.cpu_mhz`, `system.cpu_mhz_max` | Current and top processor clock. Windows and Linux. |
| `system.cpu_watts` | Processor package power. Linux when the kernel lets users read RAPL, Windows while LibreHardwareMonitor runs, which also gives `system.cpu_temp`. |
| `system.gpu_watts`, `system.gpu_watts_max`, `system.gpu_mhz` | Graphics card power, power limit and clock, also per card under `system.gpus`. NVIDIA on Windows and Linux, AMD on Linux. |
| `system.on_battery`, `system.pc_battery`, `system.pc_battery_seconds` | Laptop battery: unplugged, charge in % and time left. |
| `system.disk_read`, `system.disk_write` | Disk activity in MB/s. |
| `system.uptime_seconds` | Time since the PC started. |

## Batteries

The **Batteries** widget shows the connected devices that report their battery. Where the levels come from depends on the system:

- **Windows:** Bluetooth devices, Logitech devices through G HUB (which must be running), Xbox controllers (four levels only, which is all Windows provides), and PS5 controllers read straight over USB or Bluetooth. A Bluetooth device you pick in **Devices to show** stays on screen once disconnected, with its last known level.
- **macOS:** Bluetooth devices and controllers, the MacBook's own battery, and Logitech devices through G HUB.
- **Linux:** what the system reports through UPower (Bluetooth devices, controllers and many Logitech devices), and SteelSeries headsets.
