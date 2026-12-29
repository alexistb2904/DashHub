---
title: Dedicated Android tablet
description: Turn an Android tablet into a permanent DashHub screen and look after its battery.
order: 70
---

# Dedicated Android tablet

Enable **Dedicated tablet** in the companion and choose DashHub as your Home app in Android when asked. After unlocking, Home returns to DashHub, which can wait for the PC and reconnect. Use the companion settings to open Android's Home app settings and change back. This is separate from optional screen pinning and from a managed Android Enterprise kiosk. A dedicated tablet left on its charger turns its screen back on when the PC comes back, and skips Android's swipe screen. While the screen is off, a notification shows that it is waiting for the PC. This stops as soon as the tablet is unplugged. DashHub never bypasses a PIN, pattern or password, so leave the tablet without a screen lock if it should come back by itself.

How the Wi-Fi wake works and where it stops:

- It starts when the dashboard leaves the screen because the display turned off, in **Dedicated screen** mode, on a Wi-Fi connection, with the charger plugged in. A USB tunnel never starts it.
- The tablet asks the PC every 10 seconds. It lights the screen once it has seen the PC away and then answering again, so a PC that only restarts DashHub between two checks won't wake it.
- Unplugging the charger ends the wait for good. Plugging it back in doesn't restart it: turn the screen on once.
- It needs the **Turn the screen on** and **Run in the background** permissions that the companion asks for in Dedicated screen mode. Some brands still stop background apps aggressively. Exclude DashHub from battery optimization on those.
- The wait keeps Wi-Fi and the processor awake for up to 24 hours. After that Android may delay the checks.

## Battery health for permanently powered displays

For a dedicated screen, use the device's own charge limit when available (often 60–80%), a compatible wired charger and a ventilated mount away from PC exhaust. A charge limit is not the same as bypass charging. A plugged-in device that reports "not charging" is not proof of bypass. Companion never overrides the hardware's protections and cannot guarantee against swelling. Stop using a swollen, damaged or unusually hot battery.

The Battery section distinguishes discharge protection (existing setting) from adaptive cooling. On supported Android devices it reads battery temperature, voltage, charge/discharge current, cycle count and the OS thermal status. Missing values are shown as unavailable. Cooling caps the foreground panel brightness at 35/40 °C tiers and suspends the panel and releases keep-screen-on at 45 °C or Android critical thermal status. It recovers only after a cooler interval; these are conservative app heuristics, not certified safety cutoffs. The phone's own protections take precedence. Outside the dedicated tablet's wait for the PC, no background service or wake lock is used.

The dedicated-screen preset uses lower brightness and can release keep-screen-on when the PC is offline. An optional standby setting also lets Android turn the display off when idle. Android may require the power button or its normal wake gesture to resume; DashHub does not bypass the lock screen. While the panel is covered, WebView timers are paused and restored on wake. The local companion keeps up to 24 hours of five-minute battery samples while running; missing periods are not extrapolated. Data is shared with the paired PC over the existing local sync, not with the marketplace.

Open Android battery settings from Companion. Samsung, Pixel, Lenovo, ASUS and Sony receive manufacturer-specific guidance; support varies with the model and OS. For advanced non-root control, [Amply](https://github.com/d4rken-org/amply) is an optional separate app with its own supported-device list and ADB/Shizuku setup. DashHub does not write undocumented OEM settings, automatically invoke Shizuku, or claim a verified charge limit. A compatible externally controlled USB switch or smart plug may be useful for unsupported devices, but cycling the battery can add wear. Use an independent fail-safe and do not rely on the PC being online. An experimental direct Shelly Gen2+ consumer plug controller is available from the Android Battery section, with a default 40–70% window. Use a plug dedicated solely to this charger, already configured to restore power on reboot, with Auto ON between 60 and 3600 seconds and Auto OFF disabled. DashHub verifies the outlet identity and fail-safe before each cut, sends a bounded timer, and restores power when the panel leaves the foreground. An independent hardware timer is essential because Android can kill or suspend the app. It does not force the power back off after a manual or timer override. Authenticated RPC, other relays, MQTT, arbitrary HTTP and USB power controllers are not supported here. Do not disable your plug’s security to make it compatible. This is experimental and needs physical qualification. [Shelly Switch RPC](https://shelly-api-docs.shelly.cloud/gen2/ComponentsAndServices/Switch/).
