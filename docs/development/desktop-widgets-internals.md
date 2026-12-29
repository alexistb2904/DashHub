---
title: Desktop widgets internals
description: How DashHub draws widgets on the desktop, what was measured and what was tested.
order: 110
---

# Desktop widgets internals

## One window per monitor

Two ways of drawing the widgets were measured on Windows 11, with a test page that changes every second and nothing covering it. The monitors were 2560 × 1440 and 1920 × 1080. Memory is the private memory of all the processes, the processor is in percent of one core.

| Widgets | Monitors | One window per monitor | One window per widget |
| --- | --- | --- | --- |
| 1 | 1 | 195 MB, CPU 0.3 %, GPU 0.03 % | 162 MB, CPU 0.1 %, GPU 0.02 % |
| 5 | 1 | 198 MB, CPU 0.1 %, GPU 0.02 % | 267 MB, CPU 0.4 %, GPU 0.08 % |
| 15 | 1 | 206 MB, CPU 0.1 %, GPU 0.04 % | 547 MB, CPU 5.6 %, GPU 0.24 % |
| 1 | 2 | 246 MB, CPU 0.1 %, GPU 0.04 % | 188 MB, CPU 1.3 %, GPU 0.03 % |
| 5 | 2 | 255 MB, CPU 0.4 %, GPU 0.04 % | 404 MB, CPU 2.1 %, GPU 0.15 % |
| 15 | 2 | 276 MB, CPU 0.9 %, GPU 0.10 % | 931 MB, CPU 6.3 %, GPU 0.46 % |

DashHub uses one window per monitor. A window per widget only wins with a single widget, and its cost grows with each one. The real app, with five widgets on two monitors and one of them covered, used 0.3 % of one core and about 340 MB in a debug build. Suspending a page brings its processor use to zero but does not give its private memory back.

## How it works

The server decides what goes where. It keeps one page per monitor under `desktop` in `deck.json`, apart from the pages of the screens, so a screen or an older DashHub never receives them. The options are under `desktop` in `settings.json`. The app opens a transparent window for each monitor that has widgets, on the address the server gives it (`/desktop?page=…`), and limits it to the rectangles the page reports. These windows can't call the app, like every page the server serves.

Desktop pages are left out of the profiles: changing profile changes the screens only.

Widgets that stay on top (`front` in the deck) go in a second window on the same monitor, opened only when there is one, on `/desktop?page=…&front`. Its id is the one of the page followed by `-front`. It is the same window at another level: topmost on Windows, the floating level on macOS, `keep_above` on X11 and the top layer on Wayland. It never rests because of other windows.

Clicks go through a widget of that window when it has `through`, or while its `clickWhen` is false. The page sends those rectangles apart, as `through`. macOS and Linux leave them out of what takes the mouse. On Windows, a window takes the mouse everywhere or nowhere, so it gets `WS_EX_TRANSPARENT`. When only some of its widgets are clickable, DashHub looks at the pointer every 30 ms to turn it on and off, with no mouse hook.

What the action `flow.desktop_widget` changes is kept apart from the deck, under `moved` in `desktop.json`, and sent to the pages of this computer with the options. A widget that an action hides counts for nothing: a window with no other widget closes.

Each system has one file in `apps/desktop/src-tauri/src/desktop/`:

- **Windows**: an ordinary window kept right above the desktop and cut to its widgets with `SetWindowRgn`. It is never attached to Explorer's own windows and no mouse hook is used.
- **macOS**: a borderless panel one level above the desktop icons, on every Space. It takes the mouse only while the pointer is over a widget.
- **Linux on X11**: a window kept below the others and cut to its widgets.
- **Linux on Wayland**: a surface of the bottom layer, through `gtk-layer-shell`. It works where the desktop supports layers: KDE Plasma, Sway, Hyprland. DashHub starts without the library, and the editor says that it is missing.

On Linux, the server follows the windows, because no desktop tells a window that it is covered. KWin, Sway and Hyprland tell it at once when one opens, closes or moves. On X11 that takes `xprop`: without it, DashHub looks every five seconds. A covered window keeps its last picture, so the widgets are there before their page runs again.

WebKit must not run with `WEBKIT_DISABLE_DMABUF_RENDERER=1` there. In a transparent window, it then only keeps what changed last, and the rest of the widgets disappears. DashHub only sets it with NVIDIA's own driver and in the AppImage, where the window could stay blank without it.

"Show desktop" (Meta+D) in KDE on Wayland hides everything that is not the desktop of Plasma or a panel, the widgets included. They come back when it ends.

GNOME on Wayland doesn't let an app put anything on the desktop. The editor says so. Log in with an X11 session to use the widgets there.

## What was tested

"Ran" means that the real app did it on that system. "Test desktop" is a virtual display (Xvfb with openbox, headless sway) in Ubuntu 24.04 under WSL: the real app ran there, without a real monitor, mouse or graphics card. "KDE VM" is Fedora 44 with Plasma on Wayland in VirtualBox, with one monitor and no graphics card. X11 went through XWayland there.

| Area | Windows 11 | macOS | Linux |
| --- | --- | --- | --- |
| Compiles | Yes | Yes, in the workflows. The widgets were never run on a Mac | Yes |
| Widgets on two monitors, transparent background | Ran, both at 100 % | Not tested | Test desktop, X11 and sway |
| Clicks go to Explorer outside of the widgets | Ran, checked with the window under the pointer | Not tested | Not tested |
| Covered widgets rest, then come back whole | Ran | Not tested | KDE VM, Wayland and X11. Test desktop, X11 and sway. Virtual KWin 6.8 with WebKitGTK 2.54 on an Intel card |
| Server restarted, on the same port and on a new one | Ran | Not tested | Not tested |
| Explorer restart, change of display | Simulated with the messages Windows sends | Does not apply | Not tested |
| Hidden during a full screen app | Ran, with a test window | Does not apply | Does not apply |
| Wallpaper in the preview | Ran | Not tested | Sway on the test desktop. Only the parsers for GNOME and KDE |
| A monitor that goes and comes back, new resolution | Automated test of the layout | The same | The same |
| Widgets stay behind a file manager that opens | Ran, with a window like the one Explorer makes | Not tested | KDE VM |
| Widgets always on top | Not tested | Not tested | Virtual KWin 6.8: over a maximized window, while the others rest |
| Clicks go through a widget on top | Ran in a small test window with the same styles, checked with the window under the pointer | Not tested | Not tested |
| Windows 10, Hyprland, Cinnamon, XFCE | Not tested |  | Not tested |

### Checklist for a real machine

1. Click, double click and right click an icon that no widget covers. Drag a selection on an empty area.
2. Show the desktop (Win+D), then open a window again. The widgets stay on the desktop and go back behind the window.
3. Alt+Tab, Task View, Mission Control, Cmd+Tab: no DashHub widget window appears.
4. Restart Explorer from the Task Manager. The widgets come back.
5. Two monitors with different scaling: the widgets have the right size on both, and clicks land where they should.
6. Unplug a monitor, plug it back. Its layout returns.
7. Put the computer to sleep, wake it. Lock the session, unlock it.
8. Start a full screen game, with and without "Hide while a full screen app is open".
9. Turn on "Always on top" for one widget: it stays over a maximized window, clicks beside it reach that window, and the other widgets stay behind.
10. Click a text field in a widget and type. Then click a window and type there.
