---
title: Hardware sensors and temperatures
description: Show temperatures, loads and other hardware readings on a tile.
order: 220
---

# Hardware sensors and temperatures

## Hardware Sensors widget

Add **Sensor reading** from the Computer widget library, then choose a sensor in the tile settings. You can show a default CPU or GPU temperature or pick a specific sensor, such as a GPU hotspot or SSD temperature if your hardware reports it. Fan readings are displayed in RPM where available. To show several sensors side by side, add one tile per sensor. For the default CPU temperature, the library and tile settings list the host’s requirements. The tile shows those sources when no reading is available.

- **Windows:** DashHub uses its existing native GPU readings and can list temperature and fan sensors from LibreHardwareMonitor or OpenHardwareMonitor when either is running. It also reads HWiNFO when its DashHub extension is enabled (see below). For AIDA64, open **Preferences → Hardware Monitoring → External Applications**, enable **Shared Memory**, and select which sensors to share. DashHub never starts these programs or changes their settings.
- **Linux:** DashHub reads temperature and fan channels from the kernel's [hwmon interface](https://docs.kernel.org/hwmon/sysfs-interface.html), without running `sensors` or requesting root access. If hwmon has no readable temperature, it also checks the kernel thermal zones. Which channels exist depends on the loaded drivers and their permissions.
- **macOS:** DashHub reuses its native Apple SMC reader to list CPU and GPU temperature keys and fan speeds where the Mac exposes them. It doesn't require a third-party app. See [macOS hardware support](../getting-started/macos.md) for model and OS limitations.

The data stays on the PC and the DashHub screens you've authorized. Individual readings are also available to automations and other widgets through `sensors.items.<sensor_id>.value`.

## Windows hardware temperatures

Add **GPU temperature** from the Computer widget library. DashHub reads NVIDIA's driver directly and can also read a GPU's main temperature through Windows WDDM when the driver reports it. If neither source has a reading, the gauge shows a dash instead of 0 °C. For more than one GPU, the hardware bars can show per-card readings when available.

For CPU temperature, start [HWiNFO](https://www.hwinfo.com/) in Sensors mode, enable **Shared Memory Support** in its settings and leave it running. In DashHub, turn on **Extensions → HWiNFO**. The CPU and GPU temperature presets with “HWiNFO” in the name use that source only. On Windows, the regular CPU temperature widget tries HWiNFO when enabled, then LibreHardwareMonitor or OpenHardwareMonitor, then AIDA64. For AIDA64, enable [shared memory](https://www.aida64.com/user-manual/hardware-monitoring/external-applications) and share the **CPU Package** or **CPU** sensor. The widget shows **Unavailable** when there is no CPU reading, and its settings explain how to connect a source. The HWiNFO extension also exposes individual temperature sensors as `hwinfo.temperatures.<sensor_id>.value`.

DashHub only reads the local feed. It doesn't install or launch HWiNFO, enable sharing, or reset [its free edition's 12-hour shared-memory limit](https://www.hwinfo.com/licenses/). No DashHub admin elevation is needed to read the feed when HWiNFO permits access.
