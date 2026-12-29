---
title: Install DashHub
description: Install DashHub on Windows, Linux or macOS with one command or with an installer.
order: 10
---

# Install DashHub

## One-line install

On Windows, paste this in a PowerShell window (a normal one, not "Run as administrator"):

```powershell
irm https://raw.githubusercontent.com/alexistb2904/DashHub/main/install.ps1 | iex
```

On Linux or macOS, paste this in a terminal:

```sh
curl -fsSL https://raw.githubusercontent.com/alexistb2904/DashHub/main/install.sh | bash
```

The script finds the latest release, checks the download against the release's SHA-256 checksums and installs DashHub for your account:

- Windows: it runs `DashHub_x.y.z_x64-setup.exe` silently, which installs in `%LOCALAPPDATA%\DashHub` without admin rights.
- macOS: it puts the app for your processor (Apple silicon or Intel) in Applications, or in `~/Applications` if your account can't write to Applications. It removes the download quarantine, so the first launch doesn't stop at Gatekeeper. If you have Homebrew, it asks about the optional tools: `ffmpeg` for videos, `brightness` for external monitors on an Intel Mac, and `nowplaying-cli` before macOS 15.4.
- Linux: it installs the `.deb` with apt, the `.rpm` with dnf or zypper, and the AppImage on other distributions. The AppImage goes in `~/.local/share/DashHub`, with a menu entry and a `dashhub` command in `~/.local/bin`, and the script offers to install the udev rule described in [DashHub on Linux](linux.md). Only x86_64 is built for Linux. If the package can't be installed, the script offers the AppImage instead. It then offers the tools DashHub uses and the optional ones. [DashHub on Linux](linux.md#install) lists the distributions and the tools.

Run the same command again to update or repair DashHub. If DashHub is running, the script closes it, installs over it and starts it again. Your settings and pages stay.

Run it as yourself, without sudo and not as administrator. On Linux the script asks for sudo itself when apt, dnf or the udev rule needs it.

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
| `--dry-run` | `-DryRun` | Downloads and checks everything, changes nothing |
| `--no-start` | `-NoStart` | Doesn't start DashHub at the end |
| `--format deb`, `rpm` or `appimage` | | Linux only: the package to install. By default the script keeps the one already installed |
| `--uninstall` | `-Uninstall` | Removes DashHub and its start-at-login entry |
| `--uninstall --purge` | `-Uninstall -Purge` | Also deletes your settings and pages, without asking |

## Download an installer yourself

Download the latest installer from the Releases page: `DashHub_x.y.z_x64-setup.exe` for Windows. It installs for your account only, without admin rights. Linux gets a `.deb`, a `.rpm` and an AppImage, set up as described in [DashHub on Linux](linux.md). A macOS build exists too, with fewer integrations.
