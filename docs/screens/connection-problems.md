---
title: Connection problems
description: What to check when a screen is not allowed, does not open the page, ignores taps or drops a cast.
order: 130
---

# Connection problems

Find what your screen shows, then follow the checks from top to bottom.

## The screen says it is not allowed

The page opened, so the network works. On the PC, open **Settings → Devices**, find the screen and click **Allow**. Then choose **Display only** or **Display and control**. The screen checks again every few seconds.

## The page does not open

1. Check that DashHub is running on the PC.
2. Type the address exactly as DashHub shows it, with the number after the colon, or scan the QR code.
3. Put the screen and the PC on the same network: same Wi-Fi name, and not the guest one.
4. Turn off any VPN, on the PC and on the screen. It often hides them from each other.
5. On Windows, allow DashHub in the firewall. Windows asks the first time DashHub starts. If you refused:
    1. Open **Windows Security > Firewall & network protection > Allow an app through firewall**.
    2. Tick `dashhub-server` for **Private**.
6. On Windows, open **Settings > Network & internet** and set the network to **Private**. On a Public network, the screens can't reach the PC.
7. On Linux, if you use a firewall, open DashHub's TCP port. It is the number after the colon in the address.

An Android phone or tablet can also use [a USB cable](android-usb-adb.md), which doesn't need the network.

## Hotel, school, office or guest Wi-Fi

On a shared network, devices use the same Wi-Fi but can't see each other. Use [Direct connection](direct-connection.md) (a hotspot or Bluetooth), a router of your own, or a USB cable for an Android device.

## The pages show but taps do nothing

The screen is on **Display only**. On the PC, open **Settings → Devices** and choose **Display and control** for it.

## The Nest Hub or Cast screen

In **Settings → Devices**, click the screen under **Your screens**. **Cast status**, in the window that opens, shows where the cast is stuck.

| What happens | What to do |
| --- | --- |
| Another app is playing | Stop Spotify, YouTube or the other cast. With **Don't interrupt what's playing** on (in **More options**), DashHub waits and comes back by itself when it's done. With it off, DashHub takes the screen back |
| The device does not answer | Check that it is on and on the same network. A router can change its address: the Google Home app shows the current one under **Device information** |
| The device answers but refuses the page | Check that nothing else plays on it and that it has internet access, which it needs to open the page. Then unplug it for ten seconds |
| The page shows but is not connected | The screen can't reach the PC. Follow [The page does not open](#the-page-does-not-open), from step 3 |

Then, in the same window, click the button next to the line that failed: **Check again**, **Show DashHub**, **Connect it** or **Reload the page**.

Under **Open it in a browser instead**, the window also has a QR code of the page address. The code holds only the address: the device still has to be allowed in **Settings → Devices**, and DashHub never opens access by itself.

## The Android app

- **The app says the PC can no longer manage it:** the pairing is lost. Tap **Scan the code** and scan a new code from **Settings → Companion Apps**.
- **The app doesn't find the PC after its address changed:** your network blocks the announcements DashHub uses (mDNS). Pair again, or change the saved address in the app: **Settings → Connection → Enter a link or address**.
- **The app asks for an update of Android System WebView:** update it from the Play Store.

## The browser is too old

An older browser shows a message saying so after about eight seconds. Update it, or see the [minimum versions](../getting-started/platforms.md#minimum-versions).
