---
title: Android over USB and ADB
description: Connect an Android device over a USB cable or ADB over Wi-Fi, and wake it when DashHub starts.
order: 90
---

# Android over USB and ADB

Use a cable or ADB for a screen that stays plugged into the PC, or when Wi-Fi doesn't work. Normal use over [Wi-Fi](android.md) needs neither. New to USB debugging? The [step-by-step guide](https://dashhub.alexistb.com/docs/android#usb) covers it from the start.

## Before you start

1. Install DashHub Companion on the device.
2. Install Google's [Android SDK Platform Tools](https://developer.android.com/tools/releases/platform-tools) on the PC. DashHub looks for ADB on the PATH and in the usual Android SDK folders.
3. Give the PC access to the device:
   - **Windows** may need the phone's USB driver.
   - **Linux** may need the Android udev rules: `android-sdk-platform-tools-common` on Debian and Ubuntu, `android-udev` on Arch. Fedora already has them in systemd. Then plug the phone in again. `adb devices -l` must list it as `device` without `sudo`, not as **no permissions**.
4. Restart DashHub.

## USB cable

1. Turn on USB debugging on the phone.
2. Connect it with a data cable, and accept this computer on the phone.
3. On the PC, open **Settings → Companion apps**, find the device and choose a profile.
4. Click **Open DashHub**, then confirm the pairing on the phone.

## ADB over Wi-Fi (Android 11+)

1. On the phone, turn on **Wireless debugging** and open the pairing-code dialog.
2. On the PC, in **Settings → Companion apps**, enter the address and the six-digit code of that dialog.
3. Connect with the address on the main Wireless debugging screen, which may have a different port.
4. Select the connected device and open DashHub.

## Good to know

- DashHub opens one tunnel at a time. Reopen it from the PC when the link is lost or after DashHub restarts, unless the tablet [wakes over USB](#wake-a-usb-tablet-when-dashhub-starts).
- **Close the tunnel** ends the connection at once.
- The dashboard on the phone gets no admin rights on the PC.
- Turn debugging off on a phone once you no longer need it.
- Never open ADB ports to the Internet.

## Wake a USB tablet when DashHub starts

Open the tablet under **Settings → Companion apps** and turn on **Wake over USB when DashHub starts**. The switch only appears for a tablet paired over a USB cable, and it is off by default. Tablets without it behave as before.

Each time DashHub starts, it looks for that tablet among the ADB devices for about three minutes. It only takes a device that is plugged in by cable, already authorized for USB debugging on this PC and has the same serial number as the one that was paired. It then rebuilds the USB tunnel, sends `KEYCODE_WAKEUP` to turn the screen on and opens the dashboard with the profile chosen the last time the tunnel was opened from the PC.

Limits:

- It never unlocks Android. With no screen lock, a dedicated tablet shows the dashboard directly. With a PIN, pattern or password, the screen lights up on the lock screen and the dashboard is behind it. Unlock within two minutes, or the phone's settings and battery reports won't pair for that tunnel (the dashboard itself still loads).
- Only one tablet is woken, since DashHub runs one USB tunnel at a time. If several tablets have the option on, the first one found wins.
- A tablet that is not plugged in, not yet authorized, or only reachable over ADB over Wi-Fi is skipped. Nothing is retried after the first three minutes.
- Companion 0.3.7 and older still open, but behind the usual confirmation on the phone. Newer versions skip it because only ADB and system apps may call the entry point DashHub uses.
- ADB trusts the serial number a USB device reports. Someone with physical access to the PC who plugs in a device faking the tablet's serial within those three minutes would get its tunnel and its dashboard profile. Leave the option off on a PC in a shared space.
- A PC USB port often stops powering the tablet while the PC is off. The tablet then runs on battery until DashHub starts again.
