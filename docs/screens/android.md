---
title: Android Companion
description: Connect an Android phone or tablet to DashHub over Wi-Fi or Bluetooth with the Companion app.
order: 50
---

# Android Companion

DashHub Companion shows your dashboard on an Android phone or tablet, while DashHub keeps running on your computer.

It needs Android 5 or later, with Android System WebView 95 or later. On Android 5, update Android System WebView from the Play Store first. If it is too old, the dashboard shows a message asking you to update. For Android 4.4 or older, see [Android 2.3 to 4.4](old-android.md).

## Connect over Wi-Fi

Both devices must be on the same local network.

1. On the PC, open **Settings → Companion Apps**, click **Pair an Android device** and choose **With the app**.
2. **Say whether the app is installed.** If it isn't, choose **No, not yet**, scan the **Download code** with the phone's own camera app, open the downloaded file and install it. Android may ask you to allow installs from your browser. Then click **The app is installed**. If you have the app already, choose **Yes, it's installed**.
3. **Scan the pairing code.** Open DashHub Companion, tap **Scan the code** and point the camera at the code. It works once and lasts two minutes, then DashHub shows a new one by itself. The phone asks **Pair with this computer?**: tap **Pair**.
4. **Check what it can do.** The phone's taps control this PC right away (**Display and control**). If it should only show the pages, choose **Display only** here, or later in **Settings → Devices**. A phone you paired before keeps the choice it had.

If the code is hard to read, pinch to zoom or use +/−. Without a camera, click **Copy pairing link** on the PC, then tap **Enter a link or address** in the app and paste it. If you scan the download code with DashHub Companion, the app tells you to go to the next code.

Good to know about addresses:

- **An address without pairing.** You can paste a dashboard address in the app and allow it in **Settings → Devices**. The dashboard opens, but the PC can't change the phone's settings. To pair it, open **Settings → Connection** in the app and tap **Pair again with a new code**. When you forget a device on the PC while its address is still allowed, the dashboard still opens too, and the first page of the app shows **Scan the code** to pair it again.
- **The PC gets a new address.** A phone paired over Wi-Fi looks for the PC and reconnects by itself, usually within a minute. The PC announces itself on the local network for that, only while a phone is paired over Wi-Fi, and the phone checks that it is the same PC. If your network blocks these announcements (mDNS), pair again, or change the saved address with **Enter a link or address** in **Settings → Connection** in the app.
- **The PC's name instead of its address.** An address such as `http://my-pc.lan:47615` keeps working when the PC's address changes, because the app looks the name up each time.

Use HTTP only on a trusted local network. The app does not ignore invalid HTTPS certificates.

## Connect over Bluetooth

For a Wi-Fi where the phone and the PC can't see each other, or for no Wi-Fi at all. Update the app first: an older version refuses this code.

1. On the PC, open **Settings → Devices**, choose **Direct connection**, then **Bluetooth**, and click **Turn on the Bluetooth connection**.
2. Answer **Yes, it's installed** to see the code. In DashHub Companion, tap **Scan the code**, scan it and tap **Pair**. Allow Bluetooth when Android asks. You have nothing to pair in the Bluetooth settings of the phone or the PC.
3. Choose what the phone can do, as over Wi-Fi.

If the two were paired in their Bluetooth settings before and the connection fails, remove each one from the other's settings, then scan again: a damaged pairing blocks it.

**A phone already paired over Wi-Fi needs no new code.** It learns the PC's Bluetooth address the next time it connects over the network. It goes to Bluetooth by itself when the network stops working, and back to the network when it answers again. After DashHub or the PC restarts, or once Bluetooth is back on, it reconnects by itself, usually within half a minute. To turn this off, use **Bluetooth when the network fails** in **Settings → Connection** in the app.

**What works over Bluetooth.** It carries about 1 to 2 Mbit/s and reaches a few meters. Pages, buttons, covers and lyrics work. Cameras, videos and screen mirroring are too heavy. iPhone and iPad can't use it, because iOS doesn't give web pages or this kind of app access to it: use a hotspot there, see [Direct connection](direct-connection.md).

## Choose how the screen is used

The app asks once it is paired, before it opens the dashboard for the first time. You can change the answer later in the app, in **Settings → This device**.

- **Now and then:** the screen turns off after Android's usual delay, like any other app.
- **Dedicated screen:** the dashboard stays on while charging and dims to black when idle. See [Dedicated Android tablet](android-dedicated-tablet.md) for the Home app, the wake with the PC and the battery.

In both modes, the app opens the dashboard at launch. To change that, turn off **Open the dashboard at launch** in **Settings → This device**.

Updating the app keeps your settings and your pairing. Choosing the other mode changes the screen and standby settings, and keeps the pairing.
