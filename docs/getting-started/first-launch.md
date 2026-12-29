---
title: First launch
description: What the assistant asks the first time, and where to change the look, the pages and the tray options later.
order: 20
---

# First launch

## The assistant

On first launch, an assistant asks a few questions. Everything can be changed later, so keep what is already selected when you are unsure.

1. **Language.** It starts with the language of your system.
2. **Where you want your widgets.** On another screen, on this computer's own desktop, or on both. For another screen, say which one: an Android phone or tablet, an iPhone or iPad, a Cast device, another browser, or a Stream Deck. With the desktop only, the steps about screens don't show, and DashHub still makes a few pages in case you add a screen later.
3. **Style.** **Complete** is selected at the start. **Minimal** gives you a plain black theme and a few pages with large items, and skips the steps about profiles and pages. It comes with a few automations, and **Turn on the automations** decides whether they run.
4. **Theme.** Twelve to choose from, then the colors, the corners and the navigation bar, with a live preview. All of it is optional.
5. **Linux** or **macOS permissions**, on these systems only: the tools and permissions DashHub needs. On Linux, the step shows only when something is missing.
6. **Apps.** Tick the ones you use. Each one gets a button in your profiles, and its extension is turned on when there is one. The best-known apps DashHub finds are already ticked, and so are everyday extensions such as Calendar, Weather and Notes. OBS and Streamlabs are left for you to tick.
7. **Profiles.** Simple ones with a few large tiles, or more complete ones for gaming, streaming, work, your home and more. Point at one to see its real pages. **Everyday** is ticked at the start.
8. **More pages**, if you want some, one theme at a time or all of them.
9. **Settings.** The extensions that still need something, such as a token or an address, and **AI Agents** until one of your agents has sent a first signal. You can skip this and do it later in the editor's **Extensions** panel. The step doesn't show when nothing is missing.
10. **Desktop**, if you chose it: a small set of widgets, shown on your own wallpaper before anything changes, and the monitor to put it on. You can also start empty. See [Desktop widgets](../screens/desktop-widgets.md).

The question about the desktop doesn't show on a DashHub server, or on a Linux desktop that can't have widgets.

## Connect the screen

The last step, **Connect**, depends on the screen you chose:

- **Android phone or tablet:** install the Companion app, then scan the code. The step also offers a browser, a direct connection, USB and the app for old tablets.
- **iPhone, iPad or another browser:** scan the QR code or type the address, then click **Allow** when the device shows up.
- **Cast device:** search the network, then pick yours.
- **Stream Deck:** plug it into the computer.

If nothing shows up after 20 seconds, the assistant lists what usually stops it. [Connection problems](../screens/connection-problems.md) goes through each case.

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
