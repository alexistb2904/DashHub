---
title: Install DashHub
description: Install or update DashHub on Windows, Linux or macOS.
order: 10
---

# Install DashHub

## One-line install

On Windows, press the Windows key, type `PowerShell` and open it (a normal window, not "Run as administrator"). Paste this line and press Enter:

```powershell
irm https://raw.githubusercontent.com/alexistb2904/DashHub/main/install.ps1 | iex
```

On Linux or macOS, paste this in a terminal:

```sh
curl -fsSL https://raw.githubusercontent.com/alexistb2904/DashHub/main/install.sh | bash
```

Run it as yourself, without sudo and not as administrator. On Linux the script asks for sudo itself when apt, dnf or the udev rule needs it.

Next: [First launch](first-launch.md).

## Update

DashHub downloads new versions by itself. Click **Restart to update** in **Settings → Updates** or in the tray menu to install one. On Linux, the `.deb` and `.rpm` ask for your password.

You can also run the install command again: it updates or repairs DashHub. If DashHub is running, the script closes it, installs over it and starts it again. Your settings and pages stay.

From DashHub 0.5.6 or older, the script first shows what it will do, then asks once before it does it. On Linux, it also finds a [DashHub Server that runs with systemd](../server/migrate-folders.md#with-the-installer) from the old folders and updates it at the same time.

## Download an installer yourself

Get the latest installer from the [Releases page](https://github.com/alexistb2904/DashHub/releases/latest):

- **Windows:** `DashHub_x.y.z_x64-setup.exe`. It installs for your account only, without admin rights. Windows may show SmartScreen: click **More info**, then **Run anyway**.
- **Linux:** a `.deb`, a `.rpm` or an AppImage, set up as described in [DashHub on Linux](linux.md).
- **macOS:** a build with [fewer integrations](macos.md). macOS blocks the first launch: open **System Settings > Privacy & Security** and click **Open Anyway**.

## What the script does

It finds the latest release, checks the download against the release's SHA-256 checksums and installs DashHub for your account.

- **Windows:** it runs `DashHub_x.y.z_x64-setup.exe` silently, which installs in `%LOCALAPPDATA%\DashHub` without admin rights.
- **macOS:** it puts the app for your processor (Apple silicon or Intel) in Applications, or in `~/Applications` if your account can't write to Applications. It removes the download quarantine, so macOS doesn't block the first launch. If you have Homebrew, it asks about the optional tools: `ffmpeg` for videos, `brightness` for external monitors on an Intel Mac, and `nowplaying-cli` before macOS 15.4.
- **Linux:** it installs the `.deb` with apt, the `.rpm` with dnf or zypper, and the AppImage on other distributions or when the package can't be installed. The AppImage goes in `~/.local/share/DashHub`, with a menu entry and a `dashhub` command in `~/.local/bin`, and the script offers to install its [udev rule](linux.md#one-time-step-for-the-appimage). It then offers the tools DashHub uses and the optional ones. Only x86_64 is built for Linux. [DashHub on Linux](linux.md#install) lists the distributions and the tools.

## Options

Options go after `bash -s --` on Linux and macOS, and after the script block on Windows:

```sh
curl -fsSL https://raw.githubusercontent.com/alexistb2904/DashHub/main/install.sh | bash -s -- --version 0.3.6
```

```powershell
& ([scriptblock]::Create((irm https://raw.githubusercontent.com/alexistb2904/DashHub/main/install.ps1))) -Version 0.3.6
```

| Linux and macOS | Windows | What it does |
| --- | --- | --- |
| `--version 0.3.6` | `-Version 0.3.6` | Installs that release instead of the latest |
| `--yes` | `-Yes` | Takes the default answer to every question |
| `--dry-run` | `-DryRun` | Downloads and checks everything, shows what would change, changes nothing |
| `--no-start` | `-NoStart` | Doesn't start DashHub at the end |
| `--format deb`, `rpm` or `appimage` |  | Linux only: the package to install. By default the script keeps the one already installed |
| `--uninstall` | `-Uninstall` | Removes DashHub and its start-at-login entry |
| `--uninstall --purge` | `-Uninstall -Purge` | Also deletes your settings and pages, without the question about them. It still asks before it removes DashHub, unless you add `--yes` or `-Yes` |
|  | `-AllowAdministrator` | Runs in a PowerShell opened as administrator, which the script refuses by default |
