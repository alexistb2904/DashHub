---
title: Connection problems
description: What to check when a screen does not show up or cannot reach the PC.
order: 130
---

# Connection problems

When the screen doesn't show up, check first that it is on the same network as the PC, and that this network is your own. On a guest, public or shared one (hotel, school, residence), devices use the same Wi-Fi but can't see each other: choose [Direct connection](direct-connection.md), use your own router, or a USB cable for an Android device. A VPN on either side has the same effect. A Cast device that answers but shows nothing is often busy with Spotify, YouTube or another Cast.

Then check that Windows allowed DashHub on this network. Windows asks the first time DashHub starts. If you refused, open **Windows Security > Firewall & network protection > Allow an app through firewall** and tick `dashhub-server` for Private. If the network is set to Public, the screens can't reach the PC: set it to Private in **Settings > Network & internet**.
