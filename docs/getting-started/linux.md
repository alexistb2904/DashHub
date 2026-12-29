---
title: DashHub on Linux
description: Install DashHub on Linux, update it, and set up the AppImage and the keyboard and mouse triggers.
order: 40
---

# DashHub on Linux

DashHub runs on Linux with almost all the features it has on Windows. [What each extension needs on Linux](linux-integrations.md) lists the limits. It was tested on Manjaro with KDE Plasma 6 on Wayland and PipeWire, and it is built to work on GNOME and X11 too.

## Install

In a terminal, this picks the right package for your distribution, checks it and installs it:

```sh
curl -fsSL https://raw.githubusercontent.com/alexistb2904/DashHub/main/install.sh | bash
```

It then lists the tools DashHub uses that are missing and asks whether to install them. It asks about each optional one separately: `ffmpeg` (videos, and the radio on this PC), `brightnessctl` (laptop screen brightness) and `ddcutil` (external monitors).

| Distribution | What the script installs |
| --- | --- |
| Debian 12, Ubuntu 22.04 and later, and what is built on them (Mint, Pop!\_OS, Kali…) | the `.deb` |
| Fedora, openSUSE Leap and Tumbleweed | the `.rpm` |
| Arch, Manjaro, Void, SteamOS, Silverblue, Bazzite and the rest | the AppImage |
| Rocky, Alma and RHEL 10, which have no WebKitGTK, or any system where the package can't be installed | the AppImage, after asking |

DashHub needs an x86_64 processor and glibc 2.35 or later, so Debian 11, Ubuntu 20.04 and RHEL 9 are too old, and Alpine (musl) isn't supported. On NixOS, start the AppImage with `appimage-run`.

Or download a package from the Releases page:

- **Debian, Ubuntu, Mint, Pop!\_OS:** `DashHub_x.y.z_amd64.deb`, then `sudo apt install ./DashHub_x.y.z_amd64.deb`
- **Fedora, openSUSE:** `DashHub-x.y.z-1.x86_64.rpm`, then `sudo dnf install ./DashHub-x.y.z-1.x86_64.rpm`, or `sudo zypper install --allow-unsigned-rpm ./DashHub-x.y.z-1.x86_64.rpm` on openSUSE
- **Anything else, Arch and Manjaro included:** `DashHub_x.y.z_amd64.AppImage`. Make it executable (`chmod +x`) and run it. Then do the one-time step below.

On first launch, the setup checks for the tools DashHub uses (`pactl`, `wl-clipboard` or `xclip`, `xdg-utils` and a few others) and for the keyboard and mouse permission. It can install what's missing on Debian, Ubuntu, Fedora, openSUSE and Arch and their derivatives, asking for your password through pkexec, or show you the command to run. You can skip it.

The `.deb` and `.rpm` packages install the udev rule for you. Unplug and replug a SteelSeries headset once after installing, or restart.

### Updates

The AppImage, `.deb` and `.rpm` update themselves: DashHub downloads a new version in the background, checks its signature, and installs it when you click **Restart to update** in Settings or in the tray menu. The `.deb` and `.rpm` ask for your password through pkexec. A copy installed with `tools/local-install/install-linux.sh` doesn't update itself: `git pull` and run the script again.

### One-time step for the AppImage

DashHub needs access to three kinds of devices: `/dev/uinput`, to press keys and move the mouse, your SteelSeries headset, to read its battery and ChatMix, and your Elgato Stream Deck. The install script and the first launch both offer to add this permission. To do it yourself, download [`70-dashhub.rules`](https://github.com/alexistb2904/DashHub/blob/main/deploy/linux/70-dashhub.rules) and run:

```sh
sudo install -m 644 70-dashhub.rules /etc/udev/rules.d/
sudo udevadm control --reload-rules && sudo udevadm trigger
```

The rule gives these devices to the user sitting at the computer, the way Steam's own rules do for controllers. Many systems already allow some of them because Steam, KDE Connect or Arctis Sound Manager is installed. If the Keyboard and Mouse actions, your headset and your Stream Deck already work, you can skip this.

If you installed this rule with version 0.5.6 or earlier and your Stream Deck stays dark, install the new one the same way, then unplug the Stream Deck and plug it back in: the older rule did not cover it.

### Optional: keyboard and mouse triggers

The automation triggers **A key or a shortcut** and **A mouse button** read your keyboards and mice, on Wayland and X11 alike. Linux keeps those devices for root and the `input` group, so this needs one more rule, [`71-dashhub-triggers.rules`](https://github.com/alexistb2904/DashHub/blob/main/deploy/linux/71-dashhub-triggers.rules). No package installs it for you:

```sh
sudo install -m 644 71-dashhub-triggers.rules /etc/udev/rules.d/
sudo udevadm control --reload-rules && sudo udevadm trigger --subsystem-match=input
```

It lets the user sitting at the computer read keyboards and mice. Every program that user runs can then read them too, as on X11, which is why it is a separate step. Skip it if you don't use these triggers. Adding yourself to the `input` group has the same effect.

DashHub picks up the permission within five seconds, and a keyboard or mouse plugged in later too. A tap on a touchpad is not a click for these triggers, because the desktop turns taps into clicks after DashHub reads the device. A real press on the touchpad counts.

## Where things are

- Settings, pages and log: `~/.local/share/com.dashhub.desktop/` (`dashhub.log` there)
- Start at login: `~/.config/autostart/DashHub.desktop`, managed by the **Start DashHub when you sign in** setting
- If the window stays blank on an NVIDIA card, DashHub already sets `WEBKIT_DISABLE_DMABUF_RENDERER=1` there and in the AppImage. Try `WEBKIT_DISABLE_COMPOSITING_MODE=1 dashhub` too. On any other card, start it once with `WEBKIT_DISABLE_DMABUF_RENDERER=1 dashhub`.
- If parts of the desktop widgets disappear while you use them, that same setting is the cause. Try `WEBKIT_DISABLE_DMABUF_RENDERER=0 WEBKIT_DMABUF_RENDERER_FORCE_SHM=1 dashhub`.
