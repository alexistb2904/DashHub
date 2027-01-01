---
title: Sound visualizer
description: Bars, circles and waves that move with the music, alone or with the lyrics around the cover.
order: 115
---

# Sound visualizer

The visualizer moves with the sound of your PC, whatever plays it: Spotify, a browser, a game. Nothing to sign in to.

1. Turn on **Sound visualizer** in **Editor → Extensions**.
2. Add **Visualizer** or **Visualizer with lyrics** to a page, or to the desktop as a desktop widget.
3. Play something.

Tap the widget to open it in full screen.

## Pick a style

**Visualizer** has fifteen styles: bars, centered bars, blocks, dots, a line, waves, mountains, northern lights, a spectrogram, and six round ones with the cover in the middle (ring, halo, particles, pulse, echoes and cosmos, where particles fly out through a colored sky that fills the widget).

**Visualizer with lyrics** uses the round styles and the **Dynamic** lyrics. In a wide widget each line starts on the left of the cover and ends on the right. In a narrower one they stay on the left, and in a tall one they go underneath. **Layout** keeps the one you prefer.

## Colors

The colors come from the cover, from your theme or from a rainbow. You can also set each one yourself: the bars, the end of their gradient, the peaks and particles, and the light behind.

## Choose what it listens to

It listens to everything the PC plays. Under **What it listens to**, add an app, an output or a microphone, turn off **Everything the PC plays** if you only want those, and set how much each one counts.

- **Sensitivity** makes the bars taller or shorter. DashHub already evens out quiet and loud songs.
- **Smoothness** goes from bars that jump on every hit to bars that fall back slowly.

On Windows 10 before version 2004, only outputs and microphones can be heard. On a Mac, only the whole computer can, and macOS asks for the **Screen & System Audio Recording** permission. On Linux, DashHub needs `parec`, which comes with the PulseAudio tools.

## What it costs

The widget draws only while there is sound and while you can see it. On a phone, a tablet or a Nest Hub it draws about 30 pictures a second, and it lowers its own quality further on a slow screen. In the Android app, [**Graphics**](../screens/android-settings.md#graphics) changes this. On our test PC, listening took less than 2% of one processor core.

The sound never leaves the PC. A screen receives the height of the bars and nothing else, and a microphone is only heard if you add it to a widget.
