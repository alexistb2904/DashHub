---
title: Build the desktop app
description: Build the desktop app on Windows, Linux and macOS, and install your own build.
order: 30
---

# Build the desktop app

## Requirements

- Python 3.11, then `python -m pip install -r apps/server/requirements.txt pyinstaller`
- Node and pnpm 10 (for `apps/ui/`)
- Rust stable
- The Tauri CLI: `cargo install tauri-cli --version "^2" --locked`, or, without installing it, `pnpm dlx @tauri-apps/cli@2` in place of `cargo tauri`
- Linux (Ubuntu 22.04): `sudo apt install libwebkit2gtk-4.1-dev libayatana-appindicator3-dev librsvg2-dev patchelf build-essential libssl-dev libxdo-dev`
- Linux (Arch, Manjaro): `sudo pacman -S --needed webkit2gtk-4.1 libayatana-appindicator librsvg rust nodejs`. Without pnpm installed, build the interface with `npx pnpm@10 --dir apps/ui install` and `npx pnpm@10 --dir apps/ui build`, then run `tools/bundle/build.py --skip-web`. If the build runs out of memory (full LTO), `CARGO_PROFILE_RELEASE_LTO=thin CARGO_BUILD_JOBS=6` eases it for a local build.
- macOS: the Xcode command line tools (`xcode-select --install`)

## Building locally

The steps are the same on Windows, macOS and Linux:

```sh
python tools/bundle/build.py          # pnpm build in apps/ui/, then PyInstaller
cd apps/desktop/src-tauri
cargo tauri build                  # app and installers
```

`tools/bundle/build.py --skip-web` reuses `apps/ui/dist` without rebuilding it. The bundled server (a `dashhub-server/` folder rather than a single file: it starts faster and antivirus software trusts it more) lands in `apps/desktop/src-tauri/resources/server/`, which Tauri ships with the app. Plugin folders whose name starts with `_`, such as the template, are left out of the bundle, except `_shared`.

What `cargo tauri build` produces, in `apps/desktop/src-tauri/target/release/bundle/`:

- Windows: `nsis/DashHub_<version>_x64-setup.exe` (per-user install, no admin rights). `cargo tauri build --bundles nsis` builds only this installer, without the `.msi`.
- macOS: `macos/DashHub.app` and `dmg/DashHub_<version>_aarch64.dmg` on Apple Silicon or `dmg/DashHub_<version>_x64.dmg` on Intel, ad-hoc signed. The release workflow builds both natively, including the bundled Python executable and architecture-specific updater signatures.
- Linux: `deb/`, `rpm/` and `appimage/`. The `.deb` and `.rpm` install the udev rule `deploy/linux/70-dashhub.rules` (SteelSeries headsets over hidraw, Stream Deck over USB, `/dev/uinput`). `sh tools/local-install/install-linux.sh` installs the local build into `~/.local` instead, without root (see [DashHub on Linux](../getting-started/linux.md)).

## The clip engine

On Windows and macOS, the **Clips** extension records with `engines/clip`, a small Rust program. `tools/bundle/build.py` compiles it and puts it in the server bundle. From a source checkout, build it once and DashHub finds it:

```sh
cd engines/clip && cargo build --release
python smoke.py target/release/dashhub-clip    # .exe on Windows: records this screen for a few seconds and checks the file
```

Its automatic clips listen with `engines/ear`, a WebAssembly program that is already built in `plugins/clips/ear`. After a change there, run `python engines/ear/build.py`. It needs the `wasm32-unknown-unknown` target of Rust.

Build it from its own folder, where `.cargo/config.toml` links the Visual C++ runtime into the program. Linux has nothing to build: DashHub drives [GPU Screen Recorder](https://git.dec05eba.com/gpu-screen-recorder/about/), which the user installs, as a separate program.

## Installing on your own PC from the repository

`tools/local-install/build-install-windows.ps1` prepares `apps/server/.venv` with the server dependencies and PyInstaller, builds the current repository (interface, server, NSIS installer), and then runs `install-windows.ps1`. Run `install-windows.ps1` alone to reinstall the last build without rebuilding.

`tools/local-install/install-windows.ps1` stops the old launch from the repository (the "DashHub" scheduled task), carries over the configuration from `data/` if the app has none yet, installs the latest built installer and starts the app. Run it in a normal Windows session (right click, Run with PowerShell). From a Microsoft Store app, Windows redirects AppData to that app's private storage, and the install would be invisible to the rest of the system.

## On Linux, from a fresh clone

```sh
git clone https://github.com/alexistb2904/DashHub && cd DashHub
python -m venv apps/server/.venv && apps/server/.venv/bin/pip install -r apps/server/requirements.txt pyinstaller
apps/server/.venv/bin/python tools/bundle/build.py          # needs pnpm
cd apps/desktop/src-tauri && cargo tauri build --bundles deb && cd ../../..
sh tools/local-install/install-linux.sh --udev                  # installs in ~/.local, without root (sudo only for the rule)
```

`sh tools/local-install/build-install-linux.sh --udev` does the last three lines in one go, from the current state of the repository.

`sh tools/local-install/install-linux.sh --uninstall` removes the app.

## Building an AppImage locally

`linuxdeploy` has to find the libraries shipped in the Python wheels, which have no search path:

```sh
export LD_LIBRARY_PATH=$PWD/apps/desktop/src-tauri/resources/server/_internal/hidapi.libs
cd apps/desktop && npx @tauri-apps/cli@2 build --bundles appimage
```

This local AppImage has no emoji font of its own. On Fedora, its window then crashes on an emoji. The release workflow adds the font (see `appimage.files` in `.github/workflows/release.yml`).
