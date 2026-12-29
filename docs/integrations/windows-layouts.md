---
title: Windows and layouts
description: Move the windows of your PC from a tile, and save and restore a layout.
order: 210
---

# Windows and layouts

The built-in **Computer** extension also moves the windows of your PC from a tile. There's nothing to install on Windows.

1. In the editor, open **Computer** in the widget library and add **Left half**, **Right half** or **Next screen**. For the rest, add a **Button** and choose one of the actions below.
2. Leave **Window** empty to act on the window you're using, or pick an app.
3. Press the tile.

**Move, snap or minimize a window** puts it on a half, a third, two thirds or a quarter of the screen. It can also center it, give it the full height, maximize, minimize or restore it, and send it to another screen. A window sent to another screen keeps its place, so a right half stays a right half.

**Bring an app to the front** shows the window of an app and opens the app only when it's closed. When the app is already in front, another press shows its next window, minimizes it or does nothing, as you prefer.

**Keep a window on top** turns it on or off for one window.

The **Open windows** widget lists what's open, with the icon of each app. Tap a window to show it, and tap the one in front to minimize it. View-only screens see the names of the apps but not the window titles.

## Save and restore a layout

1. Place your windows the way you like them.
2. Run **Save the window layout** with a name, like `Work`.
3. Add a button with **Restore a window layout** and pick that name.

Turn on **Open the apps that are closed** to have DashHub start the missing apps first. DashHub waits up to 25 seconds for their windows. If a screen is unplugged, its windows go to the main one, at the same place. A layout holds the apps and the positions of their windows. Titles aren't saved, only a scrambled fingerprint that tells two windows of the same app apart. You can keep 30 layouts. **Delete a window layout** removes one.

## What each system allows

- **Windows**: a window that runs as administrator can't be moved unless DashHub runs as administrator too. Windows on another virtual desktop are left alone.
- **macOS**: allow DashHub in **System Settings → Privacy & Security → Accessibility**. macOS doesn't let an app keep another app's window on top.
- **Linux with X11, or KDE Plasma on Wayland**: everything works.
- **GNOME on Wayland**: GNOME hides windows from other apps. Install the [Window Calls](https://extensions.gnome.org/extension/4724/window-calls/) extension, then log out and back in.
- **Sway and Hyprland**: a window you place becomes a floating window. There's no minimize and no always on top.
- **Other Wayland desktops**: they give apps no way to move windows, and the tile says so.
