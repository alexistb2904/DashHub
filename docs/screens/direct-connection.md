---
title: Direct connection
description: Link a phone and a PC with a hotspot or Bluetooth when the Wi-Fi keeps devices apart.
order: 110
---

# Direct connection

On the Wi-Fi of a school, a hotel or an office, a phone and a PC often can't reach each other, even on the same network. **Direct connection** links them without it. Choose it in the setup, on the step that connects your screen, or later in **Settings → Devices**, under **Connect a screen**. A DashHub server doesn't offer it. There are three ways:

| Way | Works with | What happens |
| --- | --- | --- |
| **This PC makes a hotspot** | iPhone, iPad, Android (even 2.3 to 4.4) and anything with Wi-Fi | The PC creates its own Wi-Fi network. Scan one code to join it, then a second one to open DashHub |
| **The phone makes the hotspot** | The same devices, when the phone can share its connection | You turn on the hotspot of the phone and connect the PC to it. The PC then uses the phone's mobile data |
| **Bluetooth** | Android, with the DashHub Companion app | No Wi-Fi at all. Slower: fine for pages, buttons and music, too slow for cameras, videos and screen mirroring |

Before it turns the hotspot on, DashHub tells you what will change: people nearby see the name of the new network, your phone leaves its current Wi-Fi, and some schools and companies don't allow personal hotspots.

- **Windows:** DashHub turns on the mobile hotspot of Windows, with the name and password you already have there. Windows needs a network connection to start it, and stops it after about five minutes with no device on it. **Keep the hotspot on** makes DashHub turn it back on.
- **Linux:** DashHub uses NetworkManager. A Wi-Fi card usually can't stay on a Wi-Fi network and make a hotspot at the same time, so the PC leaves its Wi-Fi unless it has a cable. If your firewall blocks the page, allow DashHub's TCP port for the `DashHub direct` connection.
- **macOS:** an app can't turn on Internet Sharing, so DashHub opens the right settings and shows the steps. A Mac can't share the Wi-Fi it's using. Without a cable, use the phone's hotspot or Bluetooth.

A device on the hotspot still has to be allowed, like on any other network. A device with Android 2.3 to 4.4 joins the hotspot, then opens the address DashHub shows for it in its browser. It can't use Bluetooth. For Bluetooth, see [Connect over Bluetooth](android.md#connect-over-bluetooth).
