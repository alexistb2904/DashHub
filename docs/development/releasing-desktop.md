---
title: Release the desktop app
description: Tag a version of the desktop app, its update files, its keys and the updater.
order: 40
---

# Release the desktop app

## Releasing a version

1. Set the same version number in `apps/desktop/src-tauri/tauri.conf.json` and `apps/desktop/src-tauri/Cargo.toml`.
2. Push a tag: `git tag v0.2.0 && git push origin v0.2.0`. You can also run the `release` workflow by hand from the Actions tab.
3. `.github/workflows/release.yml` builds on Windows, macOS and Linux, signs the updates, and attaches the installers and `latest.json` to a draft release `v<version>`. Review the draft and publish it: installed apps only see the version once it's published.

macOS builds are signed with DashHub's own certificate when the `MACOS_SIGNING_P12_BASE64` and `MACOS_SIGNING_P12_PASSWORD` secrets are set, and ad hoc without them. [macOS internals](macos-internals.md#signing-and-accessibility-across-updates) explains both. An Apple Developer ID needs the Apple secrets listed at the top of the workflow, and their lines uncommented in it. Without any signature, an Apple silicon Mac calls a downloaded app "damaged" and only offers to move it to the Trash. With one of the first two, macOS blocks the first launch and System Settings → Privacy and Security shows **Open Anyway** (right click, Open no longer works since macOS 15). An ad hoc signature changes with every build, so macOS asks again for Accessibility after each update. The release workflow then runs a smoke test on the macOS build: signature check, Gatekeeper verdict, the bundled server reaching `ready`, and the app starting and stopping its server.

The Windows installer isn't signed, and SmartScreen may warn on first launch.

## Updates

The app updates itself with the [Tauri updater plugin](https://v2.tauri.app/plugin/updater/). At startup and then every 6 hours, it reads the `latest.json` of the latest published release, downloads the package that matches its install, and checks its signature. It installs it when the user clicks **Restart to update**, in Settings or in the tray menu. In **Settings → Updates**, the **Update automatically** switch turns the automatic checks off. The tray menu's **Force update** downloads the latest release even when it's the installed version, then restarts into it, which repairs a broken install.

What updates itself:

- Windows: the NSIS installer (`.exe`) and the `.msi`. The installer runs in passive mode, then starts DashHub again.
- Linux: the AppImage, replaced in place. The `.deb` and `.rpm` too, with an administrator password prompt (pkexec).
- macOS: the `.app`.

An install made with `tools/local-install/install-linux.sh`, or run from the repository, doesn't update itself: Settings says so. To update it, run `git pull`, then build and install again, on Linux with `tools/local-install/build-install-linux.sh`.

DashHub Server has its own version and releases (`apps/server/VERSION`, tags `server-v*`): see [Update the server](../server/update.md).

### Keys and secrets

Updates are signed with a minisign key. The public key is in `tauri.conf.json` (`plugins.updater.pubkey`). The private key must never enter the repository. If it's lost, installed apps can no longer accept updates and have to be reinstalled by hand.

In the GitHub repository settings, under Secrets and variables → Actions:

- secret `TAURI_SIGNING_PRIVATE_KEY`: the content of the private key file.
- secret `TAURI_SIGNING_PRIVATE_KEY_PASSWORD`: its password, empty if the key has none.
- secrets `DASHHUB_ANDROID_KEYSTORE_BASE64` and `DASHHUB_ANDROID_KEYSTORE_PASSWORD`: the keystore of the Companion APK, in base64, and its password. The release fails without them when the Companion's `versionCode` is new.
- secrets `MACOS_SIGNING_P12_BASE64` and `MACOS_SIGNING_P12_PASSWORD`, optional: see [macOS internals](macos-internals.md#signing-and-accessibility-across-updates).
- the key of the OCR pack, optional: see [OCR pack](ocr-pack.md#release-setup).

To create a new pair: `npx @tauri-apps/cli@2 signer generate -w ~/.tauri/dashhub.key`, then replace `pubkey` in `tauri.conf.json`.

### Where the app looks for releases

The app and Companion first read `https://dashhub.alexistb.com/api/v1/latest.json`. The site looks for a new release on GitHub every 5 minutes at most, and downloads `latest.json` again only when it has changed, so update checks don't add to GitHub's download count. If the site fails or takes too long, they read `https://github.com/<this repository>/releases/latest/download/latest.json`. Builds that use another releases repository only read GitHub.

The app sends no token, so the repository that holds the releases must be public. To keep the code private, create a public repository that only holds the releases, then set:

- variable `DASHHUB_RELEASES_REPO`: `owner/name` of that public repository;
- secret `DASHHUB_RELEASES_TOKEN`: a fine-grained token limited to that repository, with read and write access to Contents.

The workflow then publishes the draft in that repository and builds its address into the apps it compiles. The same manifest includes the Companion APK's version code and checksum. The downloads badge excludes the manifest, signatures and checksum file.
