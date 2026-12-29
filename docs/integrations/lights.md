---
title: Lights
description: Connect Philips Hue, Elgato, Govee, WiZ, LIFX, Nanoleaf, Tapo, Kasa and other lights.
order: 150
---

# Lights

## Philips Hue and Elgato lights

In **Editor → Extensions**, both are inside the **Lights** entry. Each has its own switch.

**Philips Hue** works without a Hue account. Turn it on, then press the round button on top of your Hue bridge when DashHub asks. Lights and rooms get on and off, a brightness slider, color, white temperature and scenes.

**Elgato** Key Light, Key Light Air, Ring Light and Light Strip are found by themselves. If yours doesn't show up, enter its IP address in the settings (the Elgato Control Center app shows it). You get on and off, brightness, white temperature, and color on the Light Strip.

Neither needs anything plugged into the PC.

## Lights: Govee, WiZ, LIFX, Nanoleaf, Tapo, Kasa, Yeelight, Twinkly, Lepro and OpenRGB

The **Lights** extension drives these brands on your local network, and Lepro over Bluetooth. Only Tapo asks for an account. Each light gets on and off, a brightness slider, color and white temperature when it has them.

- **Govee:** turn on **LAN Control** for each light in the Govee Home app. Lights without it can't be reached this way.
- **WiZ**, **LIFX**, **TP-Link Kasa** and **Twinkly** are found by themselves.
- **TP-Link Tapo:** enter the email and password of your Tapo app in the settings of the extension. The lights check them on your own network, nothing goes to the internet. If the status line says that a light doesn't accept other apps, update it in the Tapo app and turn on **Third-Party Compatibility**.
- **Xiaomi Yeelight:** turn on **LAN Control** for each light in the Yeelight app. Xiaomi lights that only work with the Mi Home app can't be reached.
- **Lepro strips:** the PC needs Bluetooth and has to be near the strip. Close the Lepro app first, and disconnect the strip from Home Assistant if you use it there, because the strip only takes one connection at a time. It then shows up by itself after a few seconds, without an account. There is nothing to pair, in Windows or on the strip: don't hold its button to reset it, that would likely remove it from the Lepro app. If DashHub can't hear a strip you already use, it says so in the settings and keeps looking. DashHub stays connected to the strip so that it reacts at once. To share it with the Lepro app or Home Assistant, turn off **Stay connected to the strip** in the settings: DashHub then lets go of it after a minute without use, and the next press takes a few seconds. You can also hand it over from a button or an automation, with the action **Connect to the Lepro strip**. Only the S1-5 has been tested, already set up in the Lepro app. Lepro strips don't work with DashHub on macOS, and a future update of the strip could stop DashHub from reaching it.
- **Nanoleaf:** when the status line asks, hold the power button of the panels for 5 to 7 seconds, until they flash. DashHub keeps the key it gets and never asks again.
- **OpenRGB:** turn on the SDK server in OpenRGB (**SDK Server → Start Server**). Each device (keyboard, mouse, RAM…) shows up as one light. To switch profiles, save them in OpenRGB, then add the **OpenRGB profiles** widget, or give a button the action **Load an OpenRGB profile**. If OpenRGB runs on another computer, enter its address in the settings, under **OpenRGB address**.

If a light is missing, add its IP address in the settings, under **Light addresses**. **Lights found**, at the top of the settings, lists the lights: the pencil next to one gives it another name.

If you also use Philips Hue, WLED or Elgato lights, turn on their own extension, inside the same entry: their lights then show up in **Lights** too, next to the others. If they don't, tick them under **Brands** in the settings.

### Widgets

- **One light:** on and off, brightness and quick colors.
- **Light list:** all your lights, or the ones you pick.
- **Light color:** a full color picker.
- **Light effects:** moods such as Relax or Movie night, moving effects such as Rainbow or Fireplace, and the effects built into your lights.
- **OpenRGB profiles:** your saved profiles, one press each.

Press the name of a light in a widget to see everything it can do.
