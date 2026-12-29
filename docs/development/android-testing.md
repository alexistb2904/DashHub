---
title: Build and test the Companion
description: Build the Android Companion and check it on a real phone.
order: 90
---

# Build and test the Companion

Build the debug APK from the Gradle project in [`apps/android/`](https://github.com/alexistb2904/DashHub/blob/main/apps/android/README.md). On a real phone, test QR pairing, unplug/reconnect, Wi-Fi with no Internet, different brightness levels, return from Android Home, both charge states and ringer restrictions. The launcher role needs the device owner's approval. For the wake features, also test on a tablet on its charger in Dedicated screen mode: shut the PC down, let the tablet's screen go off, turn the PC back on and check that the dashboard returns without touching the tablet. Repeat over USB with **Wake over USB when DashHub starts** on, then with a PIN set (the lock screen must stay), then unplugged from the charger over Wi-Fi (the screen must stay off). This project does not ship a managed kiosk, silent boot unlock, or a Play Store release.
