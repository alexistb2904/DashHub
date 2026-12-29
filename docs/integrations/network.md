---
title: Network and Wake-on-LAN
description: Watch devices on your network, test your speed and wake a PC.
order: 240
---

# Network and Wake-on-LAN

The **Network** extension is on from the start and checks `1.1.1.1`, to tell whether the internet answers. In **Editor → Extensions → Network**, list what else to watch under **Addresses to check**, one per line: an IP address, a device name, or a website address starting with `https://` for things that don't answer a simple check. Each one gets its status, how long it takes to answer, a short history and how many checks failed lately. Something is marked down only after 3 failed checks in a row, and back up after 2 good ones. You can change both numbers under **Advanced options**. The **Network monitor**, **Latency**, **Packet loss** and **Service status** widgets show the results.

Automations can react to `network.targets.<name>.up`, for example to warn you when the internet drops. `<name>` is the address in lowercase, with `_` in place of anything that isn't a letter or a digit: `network.targets.1_1_1_1.up`.

The **Speed test** widget measures your connection with Cloudflare's speed test when you press it. **Test the speed automatically** runs it every hour, every 6 hours or every day. It's off by default, because a test can use more than 1 GB on a very fast connection.

**Wake-on-LAN** turns on a device that's asleep or off, if the device allows it. Under **Devices to wake**, write one line per device: a name without spaces and its MAC address (the device's settings or your router's device list show it), like `NAS AA:BB:CC:DD:EE:FF`. To also see when it's awake, add the usual wake-up settings and the device's IP address, like `NAS AA:BB:CC:DD:EE:FF 192.168.1.255 9 192.168.1.20`. In `192.168.1.255`, keep the first three numbers of your device's address. The key first says the wake-up signal left, then waits for the device to answer before saying it's awake. DashHub can't wake the PC it runs on, since it sleeps with it: for that, use something that stays on, like your router, a NAS, a Raspberry Pi or a phone app.
