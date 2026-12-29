---
title: Android Companion
description: Connect an Android phone or tablet to DashHub over Wi-Fi or Bluetooth with the Companion app.
order: 50
---

# Android Companion

The companion shows your existing DashHub dashboard on an Android phone or tablet with Android 5 or later. Your computer still runs DashHub and owns profiles, widgets and automations. The Android app controls its own display, standby and audio. The desktop app still uses Tauri.

On Android 5, update Android System WebView from the Play Store before you open the dashboard. The dashboard needs WebView 95 or later. If yours is older, it shows a message asking you to update.

## First launch

Start with how this screen will be used. **Occasional use** follows Android's screen timeout and doesn't open the dashboard automatically. **Dedicated screen** suggests keeping the panel awake while charging, using a dim black standby screen, and opening the saved dashboard on launch. Pair over Wi-Fi first unless you need ADB.

On a dedicated screen, you can separately choose DashHub as Android's Home app. Android asks before changing that role; it isn't required for pairing. You can skip the choice and return to it later. If you're updating a configured phone, your existing preferences and pairing stay in place until you choose a different mode.

## Connect over Wi-Fi (recommended)

1. On the PC, open **Settings → Companion apps** and choose **Pair an Android device**.
2. **Say whether the app is installed.** If it isn't, scan the **download code** with the phone's own camera app, open the downloaded file and install it. Android may ask you to allow installs from your browser. Then click **The app is installed**. For a device on Android 4.4 or older, see [Android 2.3 to 4.4](#android-23-to-44).
3. **Scan the code.** Open DashHub Companion, tap **Scan the code** and point the camera at the **pairing code**. The download code only downloads the app: if you scan that one with DashHub Companion, the app tells you to go to the next code. You can paste the pairing link instead. Both devices must be on the same local network. A code works once and lasts two minutes, then DashHub shows a new one by itself.
4. **Check what it can do.** The phone's taps control this PC right away. If it should only show the pages, choose that here, or later in **Settings → Devices**. A phone you paired before keeps the choice it had.

The local QR scanner prefers the standard rear camera when Android exposes several lenses. It picks a preview size for the screen (up to 1080p on compatible cameras) and adjusts the preview as the screen rotates. When it sees a code that is too small to read, it zooms in by itself. When it sees none, it tries a closer view, a wider one, then the other rear cameras. Use +/− or pinch to zoom yourself when the camera supports it. It does not need Google Play services. If the camera is unavailable or you don't want to grant permission, paste the pairing link instead.

Pairing and browser access are separate. If you forget a device on the PC but its address is still allowed, its dashboard keeps opening while the app says the PC can no longer manage it. Tap **Scan the code** there and scan a new code to pair it again.

You can still paste an ordinary dashboard address and allow it in **Settings → Devices**, but doing that alone doesn't give the PC remote control of the phone's settings. If the PC gets a new address on your home network, a phone paired over Wi-Fi looks for it and reconnects by itself, usually within a minute. The PC announces itself on the local network for that, only while a phone is paired over Wi-Fi, and the phone checks that it is the same PC before it connects. If your network blocks these announcements (mDNS), pair again or update the saved address. You can enter the PC's name instead of its address, such as `http://my-pc.lan:47615`: the app looks the name up each time it connects, so it keeps working when the address changes. Use HTTP only on a trusted local network. The app does not ignore invalid HTTPS certificates.

## Connect over Bluetooth

For a Wi-Fi where the phone and the PC can't see each other, or for no Wi-Fi at all.

1. On the PC, open **Settings → Devices**, choose **Direct connection**, then **Bluetooth**, and turn the connection on.
2. In DashHub Companion, tap **Scan the code** and scan the code shown on the PC. Allow Bluetooth when Android asks. You have nothing to pair in the Bluetooth settings of the phone or the PC. If the two were paired there before and the connection fails, remove each one from the other's Bluetooth settings, then scan again: a damaged pairing blocks it.
3. Choose what the phone can do, as over Wi-Fi.

An older version of the app doesn't know this code and refuses it, so update the app first.

A phone already paired over Wi-Fi needs no new code. It learns the PC's Bluetooth address the next time it connects over the network, goes to Bluetooth by itself when the network stops working, and goes back to the network when it answers again. After DashHub or the PC restarts, or once Bluetooth is back on, it reconnects by itself, usually within half a minute. You can turn this off in the **Connection** page of the app with **Bluetooth when the network fails**.

Bluetooth carries about 1 to 2 Mbit/s and reaches a few meters. Pages, buttons, covers and lyrics work. Cameras, videos and screen mirroring are too heavy. iPhone and iPad can't use it, because iOS doesn't give web pages or this kind of app access to it: use a hotspot there, see [Direct connection](SETUP.md#direct-connection).
