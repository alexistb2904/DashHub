---
title: Manage an Android screen from the PC
description: Battery, brightness, sensors, shortcuts and diagnostics of a phone or tablet that runs the Companion.
order: 60
---

# Manage an Android screen from the PC

In **Settings → Companion Apps**, select a device to see its battery level, charging, active network, Android's Internet validation, ringer and media volume. The Internet indicator and the companion's connection status are separate; an offline Internet connection does not prevent a working local connection.

Change brightness, standby, the OLED option, screen-on behavior, media volume or ringer from the same window, then click **Save**. The phone applies the change the next time it checks in and reports its actual state. A ringer or media volume change is held for ten minutes. If the phone checks in after that, DashHub drops the change and the phone keeps its current setting. Android may refuse a ringer change that crosses Do Not Disturb, and some devices use fixed media volume. Set those permissions and Android-wide network options on the phone, not through DashHub. **Forget device** in the same window revokes its Companion pairing. If you also allowed its address as a browser, remove it separately in **Settings → Devices**.

**OLED protection** moves the whole screen by a few pixels every minute, on the dashboard and in standby, and keeps the standby clock moving. It is on by default. **Discharge protection** lets the screen turn off on a low, unplugged battery; it doesn't alter your Android charging limit. Standby uses the companion window's brightness, not the global phone brightness.

**Standby display** is what the phone shows in standby: black, a moving clock, or **DashHub's screensaver**, which keeps the page open, dimmed. When the PC is unavailable, the app shows its own notice. If you chose the pet, a page or black in [**Settings → Standby**](overview.md#when-the-pc-is-off), that screen shows instead, and **Quit** closes the app. Both need the latest version of the app.

## Graphics

If the dashboard is slow or heats the phone, open **Settings → Display → Graphics** in the app:

- **Automatic** picks one of the three levels below from the device's memory, its Android version and what its maker certified it for. The level it picked is written next to it.
- **Quality** shows every effect, as sharp and smooth as possible.
- **Normal** looks the same, with lighter animations in the sound visualizer.
- **Performance** removes the blurs and most animations, and draws the visualizer, the pet and the lyrics less often.

The choice applies to this device only.

## Light, proximity and motion

While the dashboard is open, a paired phone sends its ambient light, proximity and motion to the PC. They appear as `phones.<name>.light` (lux), `phones.<name>.near` and `phones.<name>.moving`, where `<name>` is the device name in lowercase with underscores (`phones.kitchen_tablet.near`). Use them in states, conditions and automations like any other value, for example an automation that runs when `phones.kitchen_tablet.light` changes, or when `phones.kitchen_tablet.near` becomes true. A phone without one of these sensors leaves that value out.

The phone sends a value only when it really changes, and stops reading the sensors as soon as the dashboard leaves the screen. The PC then drops its values, as it does when the phone stops checking in. A hand over the proximity sensor also wakes a dimmed standby screen. Turn this off in the app, in **Settings → This device → Light, proximity and motion**. The values go only to the paired PC.

This needs the Android app. Browsers don't give web pages these sensors, so a phone or tablet that shows the dashboard in a browser has none of them.

## Shortcuts and diagnostics

In the window of a connected device on the PC, **Open Companion settings** shows the settings of the app on that phone. **Open Android settings** opens the Android Settings app. Neither button changes Android settings. The companion must be open on the phone, and its screen not pinned. A request expires after 20 seconds.

Expand **Diagnostics** at the bottom of the **Status** card, at the top of the same window, to see the Android and SDK versions, the Companion version, device uptime, how long it has been connected, the time of its last check-in and the connection method. Device uptime measures time since Android boot (not time spent in DashHub). An older APK may leave fields blank.

For support, open the regular DashHub log on the PC (**Settings → Help → Show logs**) and look for lines starting with `Companion`. These record pairing, disconnect and reconnect, shortcut requests and ACKs, rejected credentials as generic errors and ADB outcomes. A failed ADB command writes a `Companion ADB` line with ADB's own error. Repeated authentication failures are limited; successful heartbeats are not logged. The companion lines do not include pairing codes, session credentials, addresses, device names, model names or ADB serials. Android's Logcat tag is `DashHubCompanion`. Check the rest of the log for private information before sharing it.

## Suggestions

In the app, open **Settings → About → Suggestions** to send feedback. Read replies and write back in **My feedback**. The app sends your message, Companion version, language and Android version only when you tap **Send suggestion**. The site stores a private ticket and can notify the team in Discord. Only this installation can read the conversation, with no account or PC pairing required. A ticket closes five days after the last DashHub reply if you don't write back, and is deleted 90 days after you sent it. Failed sends keep your draft, and feedback from older versions won't appear retroactively.
