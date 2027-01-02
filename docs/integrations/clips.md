---
title: Clips
description: Save the last moments of your screen when you press a key, or record a whole video.
order: 270
---

# Clips

**Clips** keeps the last moments of your screen in memory, with the sound you choose, and saves them as a video when you press a key. It can also record a whole video, from one press to the next. Nothing is written to the disk until you ask. Clips is experimental: tell us if something goes wrong on your PC.

1. In the editor, open **Settings → Clips** and turn it on. A line under the switch says what it records.
2. Add **Save clip** to a page, from the **Clips** part of the library.
3. Press it after something worth keeping. The video lands in the **Clips folder** you see under **Saved clips**, named after the game when DashHub knows it.
4. Tap the notification, on your screen or on the PC, to open the folder with the clip selected. On Windows, if a game or another app is in full screen, the folder waits until you leave it.

## Clips that save themselves

Turn on **Save a clip when I react** under **Automatic clips**, and DashHub saves the moment when you laugh, shout or say something like "oh my god". It works whenever Clips is recording, so choose **While I play a game** under **When to record** if you only want it in games.

- **Before the reaction** and **After the reaction** set what the clip holds: 30 seconds before and 20 seconds after at first. If you react again in the meantime, the clip gets longer, up to twice the time after. If the game closes first, the clip is saved right away.
- **What makes a clip** lets you leave out laughs, shouts or words.
- **Sensitivity** decides how strong a reaction has to be. DashHub also checks how much the picture moves: a small laugh in front of a still desktop is ignored, and a softer one counts when the action starts. On Linux, only the sound counts.
- **Words that make a clip** offers ready-made lists: surprise, victory, frustration, laughing, asking for a clip, great plays and scares. The last two are off at first, because players say those words all the time. Switch each list on or off, or open it to remove words and add yours. **My own words** starts empty. A list you have not changed follows the language of DashHub, and **Go back to the original words** restores one you did. Words need **Voice recognition**, about 35 MB to download once. It is the one the [assistant](../using/ai-assistant.md) uses for dictation. Laughs and shouts work without it.
- **Read the screen to name the clip** adds what the game shows, such as Victory or Game over, to the name. It needs the OCR pack, in **Settings → Vision**.

The clip is named after the game and the reason, for example "Hades II Laugh, oh my god". DashHub listens to the microphone chosen under **My microphone**, even when its switch is off. In that case your voice is not in the clip. The sound is analysed on this PC, never sent anywhere, and what you say is not kept. Keeping more seconds takes more memory, and the line under the switch shows how much.

On Linux, listening needs `parec`, from the `pulseaudio-utils` package. While automatic clips are on, the recorder there rounds the length of a clip up to 10 seconds, 30 seconds, 1, 5 or 10 minutes, so a 20 second clip can last 30.

## Record a video

Add **Record a video** to a page, from the **Clips** part of the library. Press it once to start and once more to stop. The key lights up while it records, and the video lands in the same folder as your clips. It works even when Clips itself is off, and your clips keep working during a video.

- **Pause** stops the video for a moment, and the same key carries on in the same file. After a pause, the picture can take up to two seconds to come back.
- **Video time** shows how long the video is.
- In the settings of the key, choose **Start or stop**, **Start** or **Stop**, and turn **Show a notification** off if you want none.
- **When it starts** and **When it stops** take any other actions: mute Discord and change your lights as the video starts, for example, and put everything back as it stops. The pause key has the same two lists.

The video begins up to two seconds before your press. If you change a setting while a video is recording, it applies after the video. With several screens, you get one video per screen. DashHub stops the video by itself when the disk is almost full. If the PC loses power, the video being recorded is lost.

## Settings

Everything is in **Settings → Clips**, in four parts: **Recording**, **Automatic clips**, **Sound and picture** and **Saved clips**. The keys, actions and automations of Clips are in the library with the others.

- **My microphone** is off at first. Flip its switch to be heard in the clip, and pick another microphone if you have several.
- **Audio sources** starts with what you hear on the PC. **Add a sound** adds another output or a single app. Each one has its own switch and volume. On Linux, an app always records at full volume. With SteelSeries Sonar, you can add Gaming and Chat, then turn off the first one to leave Media out.
- **When to record** decides when Clips runs: all the time, while you play a game, during a Discord call, or only when you start it. The rest of the time its recorder is closed and uses nothing. For any other moment, make an automation that runs **Turn clip recording on or off**.
- **Screens to record** shows your screens where they stand on your desk, with their numbers. Click one to record it or leave it out. At first only the main one is on. With several, a clip is one video per screen, and a screen you unplug is recorded again when it comes back.
- **Performance** sets the length, resolution, frame rate, bitrate and quality together. **Automatic** adapts to your PC. **Ultimate** records at the full size and rate of your screen for one minute. Change any of these yourself and it becomes **Custom**.
- **Bitrate**, under **Advanced options**, is how much detail each second of video keeps, whatever the resolution and the frame rate. 1080p at 15 frames per second and 40 Mb/s looks much cleaner than at 4 Mb/s, and makes a file ten times bigger. Pick a number or type your own, up to 100. It's lowered when the clip would take too much memory, or to 8 when the processor does the recording. The line under the switch shows the one in use. On **Automatic**, it follows the **Quality** you choose.
- **Video format**, under **Advanced options**: H.264 plays everywhere. H.265 makes smaller files and shows up only if your graphics card can record it.
- **Shortcut to save a clip** works in every app, full screen games included. It is empty until you choose one. Linux needs [one more permission](../getting-started/linux.md#optional-keyboard-and-mouse-triggers) for it.
- **Also show a notification on the PC** is on at first. Turn it off to keep only the banner on your screens. Windows usually hides notifications during a full screen game: you find them in the notification center afterwards.

Windows lets only a few programs record a screen at the same time. If Clips says the screen can't be recorded, close another recorder.

Clips costs nothing at all while its switch is off.

## What each system needs

| System | What to know |
| --- | --- |
| Windows 10 and 11 | Nothing to install. A single app can be recorded from Windows 10 version 2004. The "N" editions of Windows need the Media Feature Pack, in the optional features of Windows. |
| macOS 13 and later | macOS asks for the screen recording permission, and for the microphone if you turn it on. |
| Linux | Clips uses GPU Screen Recorder, a free program. If it is missing, its settings offer to install it. On Wayland, the system asks which screen to share the first time, and Clips records only that one. |

When the graphics card cannot record video, the processor does it, at 720p and 30 frames per second. Protected videos, such as Netflix in some browsers, stay black.
