# Building and releasing the desktop app

The desktop app (`desktop/`, Tauri 2 in Rust) starts the Python server bundled by PyInstaller, shows its pages in a window and stays in the notification area. The server keeps running when the window closes, so the Hub stays usable.

## Running from source

You need Python 3.11, Node.js with pnpm, and Rust for the desktop app.

```powershell
cd server
python -m pip install -r requirements.txt
```

```powershell
cd web
pnpm install
pnpm build
```

```powershell
cd server
python -m dashhub
```

This starts the server alone, with its data in `data/` at the root of the repository. Open `http://127.0.0.1:<port>/app` for the first-run assistant, then the editor. The port is in `data/settings.json`. The rest of this page builds the desktop app and the installers.

```
apps/server/dashhub/           the core: web server, action engine, extension loader, casting, translations
apps/server/dashhub/builtin/   Windows, keyboard, mouse, hardware, action chains
plugins/                  one extension per folder (plugin.py, plus widget.js when it has a widget). _template/ is a starting point, _shared/ holds what several extensions use (the player, the streaming widgets)
web/                      the interface: Hub, editor and assistant (Preact, Vite, TypeScript)
desktop/                  the desktop app (Tauri): window and tray icon
packaging/                the server bundle (PyInstaller)
data/                     your data in development, created on first launch (never committed)
```

## Requirements

- Python 3.11, then `python -m pip install -r apps/server/requirements.txt pyinstaller`
- Node and pnpm 10 (for `web/`)
- Rust stable
- The Tauri CLI: `cargo install tauri-cli --version "^2" --locked`, or, without installing it, `pnpm dlx @tauri-apps/cli@2` in place of `cargo tauri`
- Linux (Ubuntu 22.04): `sudo apt install libwebkit2gtk-4.1-dev libayatana-appindicator3-dev librsvg2-dev patchelf build-essential libssl-dev libxdo-dev`
- Linux (Arch, Manjaro): `sudo pacman -S --needed webkit2gtk-4.1 libayatana-appindicator librsvg rust nodejs`. Without pnpm installed, `npx pnpm@10` does the job. If the build runs out of memory (full LTO), `CARGO_PROFILE_RELEASE_LTO=thin CARGO_BUILD_JOBS=6` eases it for a local build.
- macOS: the Xcode command line tools (`xcode-select --install`)

## Building locally

The steps are the same on Windows, macOS and Linux:

```sh
python tools/bundle/build.py          # pnpm build in web/, then PyInstaller
cd apps/desktop/src-tauri
cargo tauri build                  # app and installers
```

`tools/bundle/build.py --skip-web` reuses `apps/ui/dist` without rebuilding it. The bundled server (a `dashhub-server/` folder rather than a single file: it starts faster and antivirus software trusts it more) lands in `apps/desktop/src-tauri/resources/server/`, which Tauri ships with the app. Plugin folders whose name starts with `_`, such as the template, are left out of the bundle.

What `cargo tauri build` produces, in `apps/desktop/src-tauri/target/release/bundle/`:

- Windows: `nsis/DashHub_0.1.0_x64-setup.exe` (per-user install, no admin rights). `cargo tauri build --bundles nsis` saves you from installing WiX for the `.msi`.
- macOS: `macos/DashHub.app` and `dmg/DashHub_0.1.0_aarch64.dmg` on Apple Silicon or `dmg/DashHub_0.1.0_x64.dmg` on Intel, ad-hoc signed. The release workflow builds both natively, including the bundled Python executable and architecture-specific updater signatures.
- Linux: `deb/`, `rpm/` and `appimage/`. The `.deb` and `.rpm` install the udev rule `deploy/linux/70-dashhub.rules` (SteelSeries headsets over hidraw, `/dev/uinput`). `sh tools/local-install/install-linux.sh` installs the local build into `~/.local` instead, without root (see [LINUX.md](LINUX.md)).

## The clip engine

On Windows and macOS, the **Clips** extension records with `engines/clip`, a small Rust program. `tools/bundle/build.py` compiles it and puts it in the server bundle. From a source checkout, build it once and DashHub finds it:

```sh
cd engines/clip && cargo build --release
python smoke.py target/release/dashhub-clip    # .exe on Windows: records this screen for a few seconds and checks the file
```

Build it from its own folder, where `.cargo/config.toml` links the Visual C++ runtime into the program. Linux has nothing to build: DashHub drives [GPU Screen Recorder](https://git.dec05eba.com/gpu-screen-recorder/about/), which the user installs, as a separate program.

## Developing without rebuilding the server

In a development build (`cargo run` or `cargo tauri dev`), the `DASHHUB_SERVER_CMD` variable starts the server from source, in `server/`:

```sh
cd apps/desktop/src-tauri
DASHHUB_SERVER_CMD="python -m dashhub" DASHHUB_DATA=/tmp/dashhub-dev cargo run
```

In PowerShell: `$env:DASHHUB_SERVER_CMD = "python -m dashhub"` before `cargo run`. A development build never registers itself to start with the system.

## How the app and the server talk

The app starts `dashhub-server --managed --data <folder>`, with standard input and output connected to it (and no console window on Windows).

- On standard output, the server only writes announcements, one per line: `DASHHUB {"event": "ready", "port": …, "url": "http://127.0.0.1:<port>/app", "hub_url": …, "lang": "en", "autostart": true}`. `ready` arrives when it listens, and again after an in-place restart (new port). `settings` arrives when the settings change or when this PC's addresses change (an interface connects, disconnects or gets a new address). Everything else goes to `<folder>/dashhub.log`.
- On `ready`, the window loads `url`. On `ready` and `settings`, the app rebuilds the tray menu and the macOS menu bar in the language it received and turns start-at-sign-in on or off (with `--hidden`: the app then starts in the notification area, without a window).
- For the widgets on the desktop (see [DESKTOP.md](DESKTOP.md)), the server also writes `desktop` (`on`, `game`, and `windows`: the page id, the address and the place of each window, and `boxes`, where that page has widgets, even hidden ones), `desktop-shape` (the rectangles of the widgets of a page, in its own pixels, and the `ratio` to those of the monitor), `desktop-keyboard` (a text field of that page wants the keyboard) and, on Linux, `desktop-rest` (whether other windows cover that page). The app answers `desktop ok`, `desktop failed <reason>` or `desktop changed` when the monitors, the taskbar or the wallpaper may have moved.
- On standard input, the app sends `recast`, `uncast`, `quit` or one of the `desktop` lines above. If the input closes, the server stops: it never outlives the app.
- If the server stops without being asked, the app restarts it after 2 s. After three stops in a row, each less than 30 s after starting, it gives up and shows an error page with the path of the log and a Retry button.
- Quit (in the tray menu) sends `quit`, waits up to 3 s, then kills the server.
- Links to anything other than `http://127.0.0.1` or `http://localhost` open in the system browser.

## Where data lives

Settings, pages, plugin configuration, icons and the log are in the app's data folder:

- Windows: `%APPDATA%\com.dashhub.desktop\`
- macOS: `~/Library/Application Support/com.dashhub.desktop/`
- Linux: `~/.local/share/com.dashhub.desktop/`

The Microsoft Store build keeps its data in its package folder and is built by `deploy/msix/build-msix.ps1`: see [MSIX.md](MSIX.md).

The `DASHHUB_DATA` variable replaces it with another folder (handy for testing). The log is `dashhub.log` in that folder, and the tray menu's **Open the log** opens it directly.

## Releasing a version

1. Set the same version number in `apps/desktop/src-tauri/tauri.conf.json` and `apps/desktop/src-tauri/Cargo.toml`.
2. Push a tag: `git tag v0.2.0 && git push origin v0.2.0`. You can also run the `release` workflow by hand from the Actions tab.
3. `.github/workflows/release.yml` builds on Windows, macOS and Linux, signs the updates, and attaches the installers and `latest.json` to a draft release `v<version>`. Review the draft and publish it: installed apps only see the version once it's published.

macOS builds are only signed ad hoc (`bundle.macOS.signingIdentity` is `-`) until you add the Apple secrets listed at the top of the workflow. Without that ad hoc signature, an Apple silicon Mac calls a downloaded app "damaged" and only offers to move it to the Trash. With it, macOS blocks the first launch and System Settings → Privacy and Security shows **Open Anyway** (right click, Open no longer works since macOS 15). An ad hoc signature changes with every build, so macOS asks again for its permissions (local network, Accessibility) after each update. The release workflow then runs a smoke test on the macOS build: signature check, Gatekeeper verdict, the bundled server reaching `ready`, and the app starting and stopping its server.

Uninstalling on macOS: turn off start at sign-in in Settings (this removes `~/Library/LaunchAgents/DashHub.plist`), quit, then move `DashHub.app` to the Trash. The data folder (below) stays, along with `~/Library/Caches/com.dashhub.desktop` and `~/Library/WebKit/com.dashhub.desktop`. The Windows installer isn't signed either, and SmartScreen may warn on first launch.

## Updates

The app updates itself with the [Tauri updater plugin](https://v2.tauri.app/plugin/updater/). At startup and then every 6 hours, it reads the `latest.json` of the latest published release, downloads the package that matches its install, and checks its signature. It installs it when the user clicks **Restart to update**, in Settings or in the tray menu. **Settings → Updates** can also turn automatic checks off. The tray menu's **Force update** downloads the latest release even when it's the installed version, then restarts into it, which repairs a broken install.

What updates itself:

- Windows: the NSIS installer (`.exe`) and the `.msi`. The installer runs in passive mode, then starts DashHub again.
- Linux: the AppImage, replaced in place. The `.deb` and `.rpm` too, with an administrator password prompt (pkexec).
- macOS: the `.app`.

An install made with `tools/local-install/install-linux.sh`, or run from the repository, doesn't update itself: Settings says so, and `git pull` updates it.

DashHub Server has its own version and releases (`apps/server/VERSION`, tags `server-v*`): see [SERVER.md, Update](SERVER.md#update).

### Keys and secrets

Updates are signed with a minisign key. The public key is in `tauri.conf.json` (`plugins.updater.pubkey`). The private key must never enter the repository. If it's lost, installed apps can no longer accept updates and have to be reinstalled by hand.

In the GitHub repository settings, under Secrets and variables → Actions:

- secret `TAURI_SIGNING_PRIVATE_KEY`: the content of the private key file.
- secret `TAURI_SIGNING_PRIVATE_KEY_PASSWORD`: its password, empty if the key has none.

To create a new pair: `npx @tauri-apps/cli@2 signer generate -w ~/.tauri/dashhub.key`, then replace `pubkey` in `tauri.conf.json`.

### Where the app looks for releases

The app and Companion first read `https://dashhub.alexistb.com/api/v1/latest.json`. The site looks for a new release on GitHub every 5 minutes at most, and downloads `latest.json` again only when it has changed, so update checks don't add to GitHub's download count. If the site fails or takes too long, they read `https://github.com/<this repository>/releases/latest/download/latest.json`. Builds that use another releases repository only read GitHub.

The app sends no token, so the repository that holds the releases must be public. To keep the code private, create a public repository that only holds the releases, then set:

- variable `DASHHUB_RELEASES_REPO`: `owner/name` of that public repository;
- secret `DASHHUB_RELEASES_TOKEN`: a fine-grained token limited to that repository, with read and write access to Contents.

The workflow then publishes the draft in that repository and builds its address into the apps it compiles. The same manifest includes the Companion APK's version code and checksum. The downloads badge excludes the manifest, signatures and checksum file.

### Building an AppImage locally

`linuxdeploy` has to find the libraries shipped in the Python wheels, which have no search path:

```sh
export LD_LIBRARY_PATH=$PWD/desktop/src-tauri/resources/server/_internal/hidapi.libs
cd desktop && npx @tauri-apps/cli@2 build --bundles appimage
```

## Installing on your own PC from the repository

`tools/local-install/build-install-windows.ps1` prepares `apps/server/.venv` with the server dependencies and PyInstaller, builds the current repository (web, server, NSIS installer), and then runs `install-windows.ps1`. Run `install-windows.ps1` alone to reinstall the last build without rebuilding.

`tools/local-install/install-windows.ps1` stops the old launch from the repository (the "DashHub" scheduled task), carries over the configuration from `data/` if the app has none yet, installs the latest built installer and starts the app. Run it in a normal Windows session (right click, Run with PowerShell). From a Microsoft Store app, Windows redirects AppData to that app's private storage, and the install would be invisible to the rest of the system.
