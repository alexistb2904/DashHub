---
title: Android over USB and ADB
description: Connect an Android device over a USB cable or ADB over Wi-Fi, and wake it when DashHub starts.
order: 90
---

# Android over USB and ADB

New to USB debugging? The [step-by-step guide](https://dashhub.alexistb.com/docs/android#usb) covers it from the start.

These alternatives are under **Settings → Companion apps** for dedicated devices. Normal Wi-Fi does not require either. Install the companion APK and Google's [Android SDK Platform Tools](https://developer.android.com/tools/releases/platform-tools). DashHub looks for ADB on the PATH and in usual Android SDK locations. Windows may require the phone's USB driver; Linux may require Android USB rules. Restart DashHub after installing Platform Tools or changing its PATH.

On Linux, `adb devices -l` must list the phone as `device` without `sudo`. **no permissions** means the Android udev rules are missing: install them from your distribution (`android-sdk-platform-tools-common` on Debian and Ubuntu, `android-udev` on Arch), then plug the phone in again. Fedora already has them in systemd.

- **USB:** enable USB debugging, connect a data cable and accept this computer's authorization on the phone. Find the device on the PC, choose a profile, and open DashHub. Confirm the pairing on the phone. Use **Close the tunnel** to revoke this live connection.
- **ADB over Wi-Fi (Android 11+):** enable **Wireless debugging** and open the pairing-code dialog. In DashHub enter the dialog's address and six-digit code. Then connect using the address on Android's main Wireless debugging screen, which may have a different port. Select the connected device and open DashHub.

ADB is opt-in. The desktop creates one restricted tunnel at a time. Reopen it from the PC after losing the reverse mapping, or after restarting DashHub unless the tablet wakes over USB (below). The companion doesn't get desktop admin rights through localhost. The Android app uses a separate, one-time native pairing ticket for telemetry and settings on each new tunnel. It never gives that token to the dashboard WebView. Disable debugging on a phone once you no longer need it. Never open ADB ports to the Internet.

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
