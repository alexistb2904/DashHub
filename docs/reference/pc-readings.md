---
title: PC readings
description: The hardware values automations can read, with their units.
order: 150
---

# PC readings

The Hardware extension only reads what a widget, an automation or the open editor uses, and an enabled automation that reads `system.*` keeps it reading with no screen connected.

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
