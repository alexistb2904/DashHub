---
title: Lights that follow music, the PC or the screen
description: Make lights follow a song, a value or the screen, correct their colors, and get warned by a light.
order: 160
---

# Lights that follow music, the PC or the screen

## Make the lights follow the music or your PC

Open a light, then **Follow**. You can also use the action **Make a light follow the music or a value** on a button or in an automation.

- **The cover of the song:** the light takes the colors of the cover, then gets its look back when the music stops.
- **The rhythm of the music:** for Lepro strips and OpenRGB devices that have a Direct mode.
- **The colors of the screen:** see below.
- **A value of DashHub:** the light goes from one color to another, for example from green to red as the processor heats up. On a keyboard or a strip, it can fill up like a gauge.

You can choose this for one light, for a brand or for all of them. The closest choice wins: a light with its own choice ignores the one made for all the lights. A light that is off stays off.

## Make the lights follow the screen

Each light takes the colors of the part of the screen it sits next to. Set it up once in **Editor → Extensions → Lights**, under **Follow the screen**:

1. Pick the **Screen**, then press **Add a light** under **Lights around the screen**. A strip shows up as a row of LEDs, a bulb as a single one.
2. Pick a side, such as **Top**, then press or drag over the LEDs that are on it. The real strip shows the same colors, so you can see where each LED is. It keeps them until you press **Turn preview off** or leave the settings. **Behind or in front** gives the average color of the whole screen, and **Dark** leaves the LEDs off.
3. Check the drawing. DashHub works out which way the strip runs from its corners, and how far it goes when it stops halfway along a side. Pull the round handles to correct where it stops, past the edge of the screen if your strip is longer, or press the name of a section to reverse it.
4. Drag a strip away from the screen, or a lamp to where it stands in the room. The farther a light is, the more of the screen it follows and the more its colors blend. To choose the part yourself, select the light, then drag its colored area or the corners of that area. **Back to the automatic area** undoes that. For an exact size, zoom in with **+** or Ctrl and the wheel, or type the values under the drawing.
5. Press **Play the test**. A moving picture fills the screen and the lights follow it.
6. Press **Follow the screen**.

The preview, the test and **Follow the screen** turn the lights on if they are all off. If you turn one off while it follows, it stays off.

The action **Lights follow the screen** starts it, stops it, or switches between the two, for all the lights or only one. Put it on a button, which stays lit while the lights follow, or use it in an automation.

The other settings:

- **Updates per second:** 15 suits a Lepro strip, 25 is the most. Bulbs stay slower, each brand has its own limit.
- **Smoothness** and **Color intensity**.
- **Minimum brightness:** at very low power, the white of some strips turns red. Raise this until dark scenes keep their color. The lights then never go fully dark, except the LEDs you marked **Dark**.
- **Pixels to ignore at each edge**, for a taskbar or a border that shouldn't count.
- **Ignore the black bars of films**.

Games in borderless or windowed fullscreen work. A game in exclusive fullscreen or a protected video such as Netflix can come out black. On Windows, the graphics card does nearly all the work. Windows only lets four programs capture the screen that way at once, so if recording apps take every place, DashHub says so and uses a slower way until one is free.

## Correct the colors of a light

Two lights rarely show the same white, and some strips turn red when they are dim. A color profile corrects what DashHub sends to a light, whether you pick a color, play an effect or follow the screen. In **Editor → Extensions → Lights**, under **Color correction**, press **Calibrate** next to a light:

1. The light shows white. Hold a white sheet of paper near it and move **Red**, **Green** and **Blue** until you see no tint. **Without correction** shows the color as it was, to compare.
2. Do the same with two dimmer whites, then look for the dimmest one the light can show.
3. Match red, green and blue with the square on the screen.
4. Give the profile a name and save it. The light uses it at once.

The last window is also the advanced mode, which **Edit profile** opens later. **Color** adds any color you want to get right, **Try a color** shows what the whole profile makes of one, and the settings below change the dimmest white, how far the correction of the whites reaches, the saturation and the contrast.

One profile can serve several lights: pick it in the list under each one. **Lepro S1-5** comes ready made, measured with a camera on one strip, and Lepro strips use it unless you choose something else. Whites chosen by temperature and the effects built into a light are not corrected.

## Be warned by a light

Create an automation, choose when it runs (a doorbell, a download that ends, a temperature that is too high), then add the action **Flash the lights**. The light flashes, then goes back to what it was doing.

## Color part of a light

The action **Paint a gradient** colors OpenRGB devices, LIFX and Lepro strips and Nanoleaf panels with one or two colors, on the whole light or on one zone, such as the logo of a keyboard.
