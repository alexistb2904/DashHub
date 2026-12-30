---
title: Which screens work
description: The kinds of screens DashHub can use, and what they show while the PC is off.
order: 10
---

# Which screens work

<img src="../media/every-screen.webp" alt="A white desk with a game on the PC monitor, and DashHub on a Nest Hub, a phone and a tablet around the keyboard" width="100%">

Your game stays on the monitor while the music, the voice channel and the mixer sit on the screens around it. Each screen can show its own profile.

<img src="../media/screens.webp" alt="DashHub on a tablet, a Nest Hub and two phones at the same time" width="100%">

DashHub was designed on a first-generation Nest Hub: a 1024 × 600 touch screen. Any screen that can load a web page works too, and the grid stretches to fill it. Landscape works best.

| Screen | How it connects |
| --- | --- |
| [Nest Hub and other Google Cast displays](cast.md) | DashHub casts the page to it |
| [Tablet, phone, Raspberry Pi or Echo Show](browser.md) | Open the address of DashHub in the browser |
| [Android phone or tablet](android.md) | The optional DashHub Companion adds full screen, display brightness and standby. Connect over Wi-Fi, or use [ADB](android-usb-adb.md) for a wired panel. A browser still works |
| [Old Android tablet](old-android.md) | A small separate app, DashHub Viewer, shows the picture your PC sends |
| [Elgato Stream Deck](stream-deck.md) | Plugged into the PC |
| [The desktop of your PC](desktop-widgets.md) | Widgets above the wallpaper |

Many devices can't reach the PC on the Wi-Fi of a school, a hotel or an office. [Direct connection](direct-connection.md) links them without it.

## When the PC is off

When the PC sleeps or can't be reached, the screen shows **Resume** and **Quit** at the top, and one of these below:

- **Clock**, the default: a dim clock, with the date, the weather and the next hours if you want them. The weather needs the Weather extension. While the PC is off, the screen gets the weather from Open-Meteo itself, so it stays current.
- **Pet**: a [small pet](../integrations/pet.md) you can feed and play with while you wait.
- **A page**: one of your pages, with only the widgets that work without the PC, such as a clock or a text. You can make a page just for this, and show the other widgets too: they keep their last values.
- **Black**: nothing but the two buttons.

Choose it in **Settings → Standby → When DashHub stops responding**. After about 35 seconds without a touch, the screen dims and the picture moves a little from time to time, to protect OLED screens. With the pet, the buttons go away and its house fills the screen. The first touch only wakes it.

- **Resume** tries the PC again. Your pages also come back by themselves when it answers. With the pet, they wait until you press **Resume** or leave the screen alone for 35 seconds, so nothing interrupts your game.
- **Quit** closes DashHub on that screen, or ends the cast. With the pet, it goes to the clock first. A browser may refuse to close a tab it did not open itself. The screen then stays black.

## The screensaver

The screensaver is for a PC that is on, when nobody has touched the screen for a while: a clock, photos, the pet, a page or a black screen. Set it in **Settings → Standby → Screensaver**. One tap brings your pages back. Each screen can have its own in **Settings → Screens**.
