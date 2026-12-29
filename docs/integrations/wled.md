---
title: WLED
description: Drive the LED strips and panels that run WLED on your network.
order: 170
---

# WLED

Drives LED strips and panels that run [WLED](https://kno.wled.ge), over your local network and without an account.

1. Set up the light with the WLED app first, so it's on the same network as the PC.
2. In **Editor → Extensions**, open **Lights** and turn on **WLED** inside it. Your lights show up under **Detected lights** after a few seconds.
3. If one is missing, enter its IP address under **Light addresses**. WLED shows it on its own page, under **Info**. A name like `wled-desk.local` works too.
4. Add a widget:
    - **WLED strip** shows one light with its real colors. Slide a finger along the strip to change the brightness, and tap a preset to play it. Tap the name of the light to open the colors, the effects, the palettes, the speed and intensity, the night light, sync and the segments. A light with a single segment doesn't show that last part.
    - **WLED lights** lists all your lights, to switch each one or all of them.

Buttons and automations can switch a light, set its brightness, color or white, play a preset, a playlist, an effect or a palette, go to the next preset, change one segment, start the night light and turn sync on or off. Pick **All WLED lights** to act on every light. With a preset, each light then plays its own preset of that name. The brightness, the effect speed and the effect intensity can also go on a slider or a knob.

A few things to know:

- Save your presets in WLED first. DashHub plays them but doesn't create or change them. It lists the first 60 of each light.
- While an effect runs, the strip shows a fresh picture of the LEDs every 2 seconds. WLED only sends this picture to one screen at a time, so the **Peek** preview on its own page stops. Turn off **Moving colors** in the widget to leave it alone.
- With **sync** on, your other WLED lights copy this one if they're set to receive in WLED.
- The night light fades out over the time you pick, then turns the light off.
- DashHub follows up to 32 lights. It connects to them only while a screen or an automation uses them.

DashHub talks straight to your lights. Nothing goes through the internet.
