---
title: Microsoft Store package
description: Build and check the MSIX package for the Microsoft Store.
order: 60
---

# Microsoft Store package

The Store build is the same Tauri app and the same bundled Python server as the installer, packed as an x64 MSIX. The GitHub installers (`.exe`, `.msi`) and `release.yml` are not affected.

## Building

```powershell
powershell -ExecutionPolicy Bypass -File deploy/msix/build-msix.ps1
```

This builds `apps/ui/`, the server (PyInstaller) and the app (`cargo build --release`), then packs `deploy\msix\out\DashHub_<version>_x64.msix`. It needs what [Build the desktop app](building-desktop.md) lists, plus the Windows SDK for `makeappx.exe` and `signtool.exe`. The Tauri CLI is not needed.

- `-SkipBuild` packs the last build without rebuilding it.
- `-TestSign` also writes a signed copy for local installs (see below).
- `-Version 1.4.0.0` sets the package version by hand.

### Package version

The Store refuses a version whose first number is 0 and keeps the fourth number for itself. The script adds 1 to the first number of the app version: DashHub 0.3.9 ships as package 1.3.9.0, and 1.0.0 will ship as 2.0.0.0. The app still shows its own version.

### Identity

The package identity must match Partner Center exactly. `deploy/msix/identity.json` holds the one of DashHub. For a fork, copy `deploy/msix/identity.example.json` over it and paste your values from Partner Center, under Product management, Product identity:

| Key | Partner Center value |
| --- | --- |
| `name` | Package/Identity/Name |
| `publisher` | Package/Identity/Publisher (starts with `CN=`) |
| `publisherDisplayName` | Package/Properties/PublisherDisplayName |
| `displayName` | the reserved product name |

Without `identity.json` the script uses a test identity (`DashHub.LocalTest`, `CN=DashHub Local Test`) and names the file `..._test-identity.msix`. That package installs locally but the Store refuses it.

### The two packages

- `DashHub_<version>_x64.msix` is unsigned. It is the one to upload: the Store signs it.
- `DashHub_<version>_x64_test-signed.msix` (with `-TestSign`) is a copy signed with a self-signed certificate kept in `Cert:\CurrentUser\My`, whose subject is the publisher. Never upload it.

To install the test package, trust the certificate once in a PowerShell run as administrator, then install:

```powershell
Import-Certificate -FilePath deploy\msix\out\DashHub-local-test.cer -CertStoreLocation Cert:\LocalMachine\TrustedPeople
Add-AppxPackage -Path deploy\msix\out\DashHub_<version>_x64_test-signed.msix
```

Quit the installer build first: both builds share the single-instance lock and the port saved in the settings. To clean up, `Get-AppxPackage alexistb.DashHub | Remove-AppxPackage` (`DashHub.LocalTest` with the test identity), then remove the certificate from `Cert:\LocalMachine\TrustedPeople`.

## What the Store build does differently

The app knows it runs from a package because Windows gives it a package family name (`package_family` in `apps/desktop/src-tauri/src/main.rs`). Nothing is decided at compile time, so the same `dashhub.exe` behaves as before outside a package.

- Updates: the GitHub updater is off. The tray menu has no update entries and Settings, Updates says the Store handles them (`reason: "store"`).
- Data: `%LOCALAPPDATA%\Packages\<family name>\LocalState\data`, by its real path, because Windows can redirect what a packaged app writes under `%APPDATA%`. Windows deletes this folder when the app is uninstalled.
- Import: on its first start, if that folder does not exist and `%APPDATA%\com.dashhub.desktop\settings.json` does, the Store build copies the whole data folder of the installer build (settings, profiles, extensions, plugin data). The installer's data is left as it is.
- Start at sign-in: the logon task runs the execution alias `%LOCALAPPDATA%\Microsoft\WindowsApps\dashhub.exe`, because the package folder changes with every update.
- `dashhub://` links: declared in the manifest.
- Firewall: the manifest opens inbound TCP 40000 to 48999 (the range the server picks its port from) and inbound UDP 5353 (mDNS, how a paired phone finds the PC again after its address changed) for `server\dashhub-server.exe`, on every network profile. Windows removes the rules on uninstall.

## Tests run

Run on 2026-12-12 on Windows 11 (build 26300), package 1.3.9.0 with the test identity, signed with the test certificate, on a PC where the installer build 0.3.9 was in use.

| Check | Result |
| --- | --- |
| `Add-AppxPackage` of the signed `.msix`, not elevated | Installed, status Ok, firewall rule and alias created |
| Launch from the Start menu entry | App and server running, server answers on `127.0.0.1` |
| Import from the installer build | Same file list, `deck.json` identical byte for byte, the installer's `settings.json` and `deck.json` unchanged afterwards |
| Python extensions | The two extensions from `extensions\` (`flightsim`, `idfm`) loaded with the 44 bundled ones |
| Action that runs a command | `windows.command` ran through `cmd`, as the signed-in user, and wrote its output file |
| Updater | `/api/admin/updates` returns `supported: false`, `reason: "store"` |
| Dashboard from the home network | A Nest Hub on the network held connections to the packaged server, on a network Windows files under Public. The PC's own LAN address answers too (403 for a device that is not allowed, as expected) |
| `dashhub://install/<slug>` | Starts the packaged app when it is closed, reaches the running one otherwise |
| Start at sign-in | `schtasks /Run /TN DashHub` started the app hidden through the alias, server ready |
| Closing the app | The server stops with it |
| Uninstall | Package, data folder, alias and firewall rule gone. The logon task stays (see below) |

Not run: a phone (none was reachable, the Nest Hub stands in for a network device), a real sign-in, a command with "Run as administrator", a Store update from one version to the next, the Windows App Certification Kit, Windows 10.

## Points to watch for certification

Nothing was removed from the Store build. These are the places where a reviewer or a user can run into a difference.

- `runFullTrust` is a restricted capability. Partner Center asks why: the app controls the PC (keys, volume, windows, commands) and starts a local server.
- Extensions and commands. DashHub runs Python extensions installed from the market and commands the user types. Store policy 10.2.2 allows code that stays within the described features, so the listing has to say that DashHub installs extensions and runs user commands.
- Firewall rule on every profile. Limiting it to Private and Domain was tried first: on a network filed under Public (the Windows default) no device could connect. The server refuses any device that is not allowed in the settings.
- Start at sign-in uses a scheduled task and not a manifest `StartupTask`, so it does not show under Settings, Apps, Startup, and the task stays after an uninstall (it then points to an alias that no longer exists and does nothing). Moving to `StartupTask` is the fix if a reviewer asks.
- Agent hooks (Claude Code and others) hold the full path of `dashhub-server.exe`, which includes the package version. DashHub rewrites them at each start, so they are stale only between a Store update and the next start. They stay in the agents' settings after an uninstall, like with the installer.
- WebView2. An MSIX cannot run the WebView2 installer that the `.exe` runs. Windows 11 always has the runtime, Windows 10 has it on updated PCs. The manifest asks for Windows 10 2004 (19041) or later.
- Installer and Store build side by side. They share the single-instance lock, the logon task name and the saved port, so only one runs at a time and the last one started owns the task. Their data folders are separate after the import.
- Icons come from `apps/desktop/src-tauri/icons` at one size each (44, 50 and 150 px), without a `resources.pri`. The Start menu scales them, so they can look soft on a high-density screen.
- Languages: the manifest lists the 16 languages of the interface.
