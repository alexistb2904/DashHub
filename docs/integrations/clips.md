---
title: Clips
description: Save the last moments of your screen as a video when you press a key.
order: 270
---

# Clips

**Clips** keeps the last moments of your screen in memory, with the sound you choose, and saves them as a video when you press a key. Nothing is written to the disk until then. The extension is experimental: tell us if something goes wrong on your PC.

1. Turn on **Clips** in **Editor → Extensions**. A line under its name says what it records.
2. Add **Save clip** to a page, from the **Clips** part of the library.
3. Press it after something worth keeping. The video lands in the **Clips folder** you see in the settings, named after the game when DashHub knows it.
4. Tap the notification, on your screen or on the PC, to open the folder with the clip selected.

## Settings

- **My microphone** is off at first. Flip its switch to be heard in the clip, and pick another microphone if you have several.
- **Audio sources** starts with what you hear on the PC. **Add a sound** adds another output or a single app. Each one has its own switch and volume. On Linux, an app always records at full volume. With SteelSeries Sonar, you can add Gaming and Chat, then turn off the first one to leave Media out.
- **When to record** decides when Clips runs: all the time, while you play a game, during a Discord call, or only when you start it. The rest of the time its recorder is closed and uses nothing. For any other moment, make an automation that runs **Turn clip recording on or off**.
- **Screens to record** shows your screens where they stand on your desk, with their numbers. Click one to record it or leave it out. At first only the main one is on. With several, a clip is one video per screen, and a screen you unplug is recorded again when it comes back.
- **Performance** sets the length, resolution, frame rate and quality together. **Automatic** adapts to your PC. **Ultimate** records at the full size and rate of your screen for one minute. Change any of these yourself and it becomes **Custom**.
- **Video format**, under **Advanced options**: H.264 plays everywhere. H.265 makes smaller files and shows up only if your graphics card can record it.
- **Shortcut to save a clip** works in every app, full screen games included. It is empty until you choose one. Linux needs [one more permission](../getting-started/linux.md#optional-keyboard-and-mouse-triggers) for it.
- **Also show a notification on the PC** is on at first. Turn it off to keep only the banner on your screens.

Windows lets only a few programs record a screen at the same time. If Clips says the screen can't be recorded, close another recorder.

Clips turned off in **Extensions** costs nothing at all.

## What each system needs

| System | What to know |
| --- | --- |
| Windows 10 and 11 | Nothing to install. A single app can be recorded from Windows 10 version 2004. The "N" editions of Windows need the Media Feature Pack, in the optional features of Windows. |
| macOS 13 and later | macOS asks for the screen recording permission, and for the microphone if you turn it on. |
| Linux | Clips uses GPU Screen Recorder, a free program. If it is missing, the settings of the extension offer to install it. On Wayland, the system asks which screen to share the first time, and Clips records only that one. |

When the graphics card cannot record video, the processor does it, at 720p and 30 frames per second. Protected videos, such as Netflix in some browsers, stay black.
