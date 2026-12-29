---
title: First launch
description: What the assistant asks the first time, and where to change the look, the pages and the tray options later.
order: 20
---

# First launch

## The assistant

On first launch, an assistant walks you through:

1. the language: the same as your system by default, or one you pick
2. where you want your widgets: on another screen, on this computer's own desktop, or on both. For another screen, you say which one: an Android phone or tablet, an iPhone or iPad, a Cast device, another browser, or a Stream Deck. With the desktop only, the setup skips what is about the screens (the style, the profiles, the pages, the connection), and DashHub still makes a few pages in case you add a screen later. The question about the desktop doesn't show where it isn't available: on a DashHub server, or on a Linux desktop that can't have widgets
3. the style: **Complete** or **Minimal**. Complete is selected at the start, with the DashHub theme. Minimal starts with a plain black theme and gives you a few pages with large items (the time, your apps, your music and its lyrics, your day, your AI agents, quick controls), and the setup skips the steps about the profiles and the pages. You can also turn on the automations that come with it
4. the theme, in both styles: twelve to choose from, then the colors, the corners and the navigation bar, with a live preview. Everything here is optional
5. on Linux and macOS, the permissions DashHub needs there
6. the apps you use. DashHub lists the programs on the PC and the services it knows. Each one you tick gets a button in the profiles you choose next, and its extension is turned on when there is one. The apps DashHub finds are ticked at the start: Discord, Steam, GitHub when Git is on the PC, and the game launchers you have. OBS and Streamlabs are left for you to tick. A launcher you don't have starts off. Everyday extensions such as Calendar, Websites, Weather, Reminders and Notes are ticked too
7. the profiles: simple ones with a few large tiles (Essentials, Just music, Quiet work, Just play), or more complete ones for gaming, streaming, Discord, work, your home and more. Point at one to see its real pages. Everyday is ticked at the start
8. more pages, if you want some, one theme at a time or all of them
9. the settings: the extensions your picks use and that still need something, such as a token or an address, then the others that are on. The step doesn't show when nothing is missing
10. the desktop, if you chose it: a small ready-made set of widgets, shown on your own wallpaper before anything changes, and the monitor to put it on. You can also start empty. See [Desktop widgets](../screens/desktop-widgets.md)
11. connecting the screen: a QR code and the address to open, then one button to allow the device when it shows up. If nothing shows up after 20 seconds, the assistant lists what usually stops it: another Wi-Fi, a typo in the address, or the Windows firewall

The starter pages use the extensions you enabled. You can skip the app steps and connect them later in the editor's **Extensions** panel.

## Change the look

<img src="../media/themes.webp" alt="The same DashHub page on two phones, dark on the left and light on the right" width="100%">

A theme sets the colors, the font, the corners, the buttons and the navigation bar, and you can edit all of it. The editor can have its own background, handy when the screens are pure black. In a color picker, **Transparent** removes the background of the tiles or of the page. If a theme's colors hide some text or blend two parts together, DashHub adjusts them just enough to keep everything readable. Turn off **Keep everything readable** in the theme to keep its exact colors on your screens. The editor itself always stays readable.

You can choose Light or Dark mode in **Settings → Appearance**, switch between them at set hours or with sunrise and sunset, or follow your PC's choice.

## Start over

In **Settings → General**, **Restore default pages and profiles** rebuilds the starter pages for your current extensions, and keeps your connections and credentials. Whenever pages are replaced this way or by the assistant, DashHub keeps the ones you had: **Get my previous pages back** in the same place puts them back. An empty page or a template you never touched is not kept.

## DashHub in the background

DashHub lives in the notification area. Closing the window doesn't stop it, so your screen keeps working. From the tray icon you can reopen the editor, start or stop casting, restart the server or quit. With several Cast devices, the menu lists each one, with a check mark while DashHub casts to it.

## Where your settings are

Your settings and pages are stored in `%APPDATA%\com.dashhub.desktop` on Windows, `~/.local/share/com.dashhub.desktop` on Linux and `~/Library/Application Support/com.dashhub.desktop` on macOS.
