---
title: Manage an Android screen from the PC
description: Battery, brightness, sensors, shortcuts and diagnostics of a phone or tablet that runs the Companion.
order: 60
---

# Manage an Android screen from the PC

In **Companion apps**, select a device to see its battery level, charging, active network, Android's Internet validation, ringer and media volume. The Internet indicator and the companion's connection status are separate; an offline Internet connection does not prevent a working local connection.

Change brightness, standby, the OLED option, screen-on behavior, media volume or ringer from the same panel. The phone applies the change the next time it checks in and reports its actual state. A ringer or media volume change is held for ten minutes. If the phone checks in after that, DashHub drops the change and the phone keeps its current setting. Android may refuse a ringer change that crosses Do Not Disturb, and some devices use fixed media volume. Set those permissions and Android-wide network options on the phone, not through DashHub. Forget the device in Companion apps to revoke its companion token. If you also allowed its address as a browser, remove it separately in **Settings → Devices**.

OLED protection moves the whole screen by a few pixels every minute, on the dashboard and in standby, and keeps the standby clock moving. It is on by default. Battery protection reduces screen-on time on a low, unplugged battery; it doesn't alter your Android charging limit. Standby uses the companion window's brightness, not the global phone brightness.

## Light, proximity and motion

While the dashboard is open, a paired phone sends its ambient light, proximity and motion to the PC. They appear as `phones.<name>.light` (lux), `phones.<name>.near` and `phones.<name>.moving`, where `<name>` is the device name in lowercase with underscores (`phones.kitchen_tablet.near`). Use them in states, conditions and automations like any other value, for example a `change` trigger on `phones.kitchen_tablet.light` or a `when` trigger on `near`. A phone without one of these sensors leaves that value out.

The phone sends a value only when it really changes, and stops reading the sensors as soon as the dashboard leaves the screen. The PC then drops its values, as it does when the phone stops checking in. A hand over the proximity sensor also wakes a dimmed standby screen. Turn this off in **Settings → This device → Light, proximity and motion**. The values go only to the paired PC.

This needs the Android app. Browsers don't give web pages these sensors, so a phone or tablet that shows the dashboard in a browser has none of them.

## Shortcuts and diagnostics

From a connected device's PC settings, **Open companion settings** returns that phone to the companion's local configuration. **Open Android settings** opens the Android Settings app. Neither button changes Android settings. The companion must be open on the phone; requests expire if it doesn't handle them shortly.

Expand **Diagnostics** at the bottom of the PC device sheet to see Android and SDK versions, the companion version, device uptime, the current connection duration and the time of its last check-in. Device uptime measures time since Android boot (not time spent in DashHub). An older APK may leave fields blank.

For support, open the regular DashHub log on the PC and look for lines starting with `Companion`. These record pairing, disconnect and reconnect, shortcut requests and ACKs, rejected credentials as generic errors and ADB outcomes. A failed ADB command writes a `Companion ADB` line with ADB's own error. Repeated authentication failures are limited; successful heartbeats are not logged. The companion lines do not include pairing codes, session credentials, addresses, device names, model names or ADB serials. Android's Logcat tag is `DashHubCompanion`. Check the rest of the log for private information before sharing it.

## Suggestions

In **About → Suggestions**, send feedback, read replies and write back in **My feedback**. The app sends your message, Companion version, language and Android version only when you tap Send. The site stores a private ticket and can notify the team in Discord. Only this installation can read the conversation, with no account or PC pairing required. A ticket closes five days after the last DashHub reply if you don't write back, and is deleted after 90 days. Failed sends keep your draft, and feedback from older versions won't appear retroactively.
