---
title: Universal remote
description: Control TVs, boxes and amplifiers from a screen, over the network, infrared or radio.
order: 190
---

# Universal remote

Turn the **Universal remote** extension on, then turn on your TV, box or amplifier. The devices DashHub recognizes show up in the settings of the extension: press **Add** next to one and follow what its screen says.

If yours isn't there, press **Add a device**. DashHub looks at the machines on your network for a few seconds and lists them under **IP address**. Pick yours: when DashHub recognizes it, the kind of device and its name are filled in. You can also type the address yourself.

The catalogue has a ready-made page called **Universal remote**: open it with **+** after the page tabs, then **Add pages from the catalogue**. For your own page, add **Full remote**, **Arrows**, **Group of buttons** or **Apps or inputs**, and choose the device in each one. A full remote can send the sound to your amplifier (**Sound goes to**) and turn it on and off with the TV (**Also turn on and off**). Keys and automations get the same buttons.

## What each device can do

| Device | How it lets DashHub in | Read back | Good to know |
| --- | --- | --- | --- |
| Android TV, Google TV, Nvidia Shield, Freebox Pop Player | Type the code the TV shows | On or off, app, volume | The device doesn't list its apps, so DashHub offers the common ones and you can type the name of another. A box that leaves the sound to the TV shows no volume. |
| LG (webOS) | Accept the message on the TV | On or off, volume, input, app | To turn the TV on, it must allow being turned on by the network. |
| Samsung (Tizen, 2016 and later) | Accept the message on the TV | On or off, and the volume on most models | The current app isn't shown. |
| Apple TV | Type one or two codes shown on the TV | On or off, app, what plays | Buttons and volume depend on the model and on what the Apple TV is plugged into. |
| Roku | Nothing to accept | Input, app, play or pause, and on or off for a Roku TV | Volume, channels and power exist only on a Roku TV. |
| Denon, Marantz | Nothing to accept | On or off, volume, input | Turn on network control in standby on the amplifier, or DashHub can't turn it on. |
| Yamaha MusicCast | Nothing to accept | On or off, volume, input, what plays | Turn on network standby to turn it on from DashHub. |
| TV over HDMI (CEC) | Nothing to accept | On or off, when the TV answers | Needs the `cec-client` program and a machine whose HDMI port speaks CEC: a Raspberry Pi, or a PC with a USB-CEC adapter. Most PC graphics cards don't. |
| Infrared or radio remote | Learn the buttons, or start from a brand | Nothing | Sent by a Broadlink box, or by an Android phone with an infrared emitter while DashHub Companion is open on it. Radio needs a Broadlink box that does radio. |

DashHub shows only what the device really reports. An infrared remote never says if the TV is on, so its power key has no state.

## When a device refuses

- **Samsung says no:** a TV that was told no once stops asking. Open **Settings → General → External Device Manager → Device Connection Manager** on the TV, allow DashHub in the device list, and add the TV again.
- **Samsung TVs from 2014 and 2015** want an encrypted link that DashHub doesn't speak. Use an infrared remote for those.
- **Apple TV:** open **Settings → AirPlay and HomeKit → Allow Access** and choose **Anyone on the Same Network**. After several wrong codes, it asks you to wait a few minutes.
- **Android TV:** if you closed the code on the TV, type anything and confirm. The TV shows a new code.
- **Roku:** open **Settings → System → Advanced system settings → Control by mobile apps** and choose **Enabled**.
- **Must be connected again:** the device forgot DashHub, often after a reset or an update. Press **Connect again** next to it.

## Infrared and radio

In the settings of an infrared remote, **Learn a button** listens to your real remote through a Broadlink box. You can also start from the ready-made buttons of a TV brand, or paste codes: a whole Flipper `.ir` file, a Pronto code or a Broadlink code. A phone can send infrared but can't learn it.

DashHub talks straight to your devices. There is no account and nothing goes through the internet. On a DashHub server in Docker, use host networking: with a bridge, DashHub can't look at your network, so type the address of the device.
