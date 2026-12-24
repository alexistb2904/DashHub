# DashHub Legacy Companion (Android 4.4)

Show the original DashHub dashboard on an old Android tablet that cannot run the modern web interface.

- **PC:** a small Node.js service opens the real DashHub page in headless Chrome/Chromium and streams JPEG frames as MJPEG.
- **Tablet:** a tiny Java app (API 19 / Android 4.4, 32-bit ARM compatible) paints those frames fullscreen on a `SurfaceView`.
- No widget is recreated by the APK. Animations, images, GIFs, fonts, layout changes and new widgets all come from DashHub.

```
DashHub (:port) -> headless Chrome -> MJPEG renderer (:41080) -> Android 4.4 APK
```

This is an optional, separate viewer. It does not change the Companion app or the DashHub server.

## Contents

| Path | Purpose |
| --- | --- |
| `server/` | Node.js 20+ renderer: Chrome DevTools screencast, pairing, MJPEG hub, touch endpoint |
| `android/` | Native Java Android project (no Gradle required) |
| `scripts/build-apk.sh` | Builds and signs `dist/DashHubLegacyCompanion.apk` (v1 + v2 signatures) |
| `scripts/allow-renderer-firewall.sh` | Adds nftables rules for the renderer port on the LAN interface and Tailscale |
| `install.sh` / `uninstall.sh` | Installs/removes the `systemd --user` service |
| `systemd/` | Unit template used by `install.sh` |

## How it works

1. `server/renderer.mjs` starts headless Chrome with a dedicated profile and forces a `1024x600` viewport.
2. Chrome loads `dashhubUrl` from the config. Use the PC's LAN address (for example `http://192.168.1.10:<port>/`), not `127.0.0.1`, and allow that address in DashHub as a regular screen. Chromium then gets only the rights that screen has in DashHub (view or control), never admin.
3. `Page.startScreencast` sends changed frames; the service keeps the newest JPEG and publishes it to MJPEG clients at up to `fps`. A cached frame is re-sent every 2.5 s when the page is static so Android clients never hit a read timeout. Slow clients drop frames above a 128 KB buffer instead of accumulating lag, and a touch briefly boosts publishing so page changes feel responsive.
4. A watchdog checks DashHub every 3 s and reloads the dashboard after DashHub restarts or becomes reachable again. A crashed Chrome is restarted automatically.
5. Devices pair with the 6-digit code from the PC and receive a random bearer token stored hashed (`SHA-256`) in `~/.local/share/dashhub-legacy-companion/devices.json`.
6. Taps and drags can be forwarded over `POST /api/touch` and replayed in Chromium through CDP.

## Requirements

- Linux or macOS PC with Node.js 20+ and Google Chrome / Chromium (`google-chrome-stable` is detected automatically).
- DashHub running and reachable from the PC. Find its address in DashHub or in its settings file (for example `~/.local/share/com.dashhub.desktop/settings.json` on Linux).
- Tablet on the same local network (or reachable over Tailscale).
- To build the APK: Android SDK with build-tools (`aapt`, `d8`, `zipalign`, `apksigner`), an Android platform jar (31 or newer), and JDK 17+.

## Install the renderer

From this folder:

```bash
./install.sh --dashhub-url=http://PC-IP:PORT/
```

`install.sh` copies `server/` to `~/.local/share/dashhub-legacy-companion/app/server`, creates `~/.config/dashhub-legacy-companion/config.json` with the given URL (or auto-detects the LAN IP and DashHub port on Linux when omitted), writes and enables `~/.config/systemd/user/dashhub-legacy-renderer.service`, starts the service, and asks for `sudo` once to add the nftables rule for the renderer port on the LAN interface and Tailscale.

On systems without `nftables`, run `./install.sh --no-firewall` and open the port in your firewall manually.

Check the service:

```bash
systemctl --user status dashhub-legacy-renderer
curl http://127.0.0.1:41080/health
cat ~/.config/dashhub-legacy-companion/config.json
```

On first start `config.json` gets a random 6-digit `pairingCode`. In DashHub, allow the address used in `dashhubUrl` as a screen with the permissions you want (control is needed for touch forwarding).

### Firewall helper

```bash
sudo ./scripts/allow-renderer-firewall.sh 41080 [IFACE] [CIDR]
```

Without arguments it detects the default-route interface and its subnet, adds the nftables rules for the renderer port, and reloads `/etc/nftables.conf` (keeping a backup). Do not expose the renderer port to the Internet.

## Install the APK

Build it (see below) and install the signed APK on the tablet:

```bash
adb install -r dist/DashHubLegacyCompanion.apk
```

On first launch the app pairs with the renderer using its saved host, port and pairing code, then shows the MJPEG stream fullscreen in landscape with the screen kept awake.

Long-press anywhere for 0.65 s to open settings:

- PC address and port
- Pairing code (from `config.json` on the PC)
- **Send touches to the PC (experimental)** — enabled by default; turn it off for a view-only screen.

## Configuration

`~/.config/dashhub-legacy-companion/config.json`:

| Key | Default | Meaning |
| --- | --- | --- |
| `dashhubUrl` | `http://127.0.0.1:8770/` | Dashboard URL loaded by Chrome. Use the PC LAN URL and allow it as a screen in DashHub |
| `host` | `0.0.0.0` | Renderer listen address (the firewall restricts reachability) |
| `port` | `41080` | MJPEG/HTTP port |
| `width` / `height` | `1024` / `600` | Viewport and frame size |
| `fps` | `12` | Maximum MJPEG frame rate (1-30) |
| `quality` | `60` | JPEG quality (20-95) |
| `touchEnabled` | `true` | Server-side switch for `/api/touch` (the APK toggle is separate) |
| `pairingCode` | random 6 digits | Code needed by `/api/pair` |
| `chromePath` | `""` | Optional explicit Chrome/Chromium path |
| `userDataDir` | state dir | Dedicated Chrome profile |

Restart after editing:

```bash
systemctl --user restart dashhub-legacy-renderer
```

Older hardware may prefer `fps: 10` and `quality: 50`.

## Renderer HTTP API

| Method | Path | Auth | Purpose |
| --- | --- | --- | --- |
| `GET` | `/health` | none | Status, Chrome connection, frame counters, last error |
| `POST` | `/api/pair` | pairing code in JSON `{code,name}` | Returns `{deviceId,token,width,height,fps}` |
| `GET` | `/stream?token=...` | device token | `multipart/x-mixed-replace; boundary=dashhublegacyframe` MJPEG stream |
| `GET` | `/api/frame.jpg?token=...` | device token | Latest JPEG frame (debug/snapshot) |
| `POST` | `/api/touch?token=...` | device token | `{action:"tap"\|"down"\|"move"\|"up", x, y}` |

Failed pairing attempts are rate-limited per source IP (8 per minute).

## Security

- Chrome only opens `dashhubUrl`; the editor and admin paths are never exposed by the renderer.
- Use a LAN address in `dashhubUrl` and give that screen only the rights it needs in DashHub. Avoid `127.0.0.1` unless you accept that the local browser is an admin client.
- Pairing requires the 6-digit code; tokens are random 32-byte values stored as SHA-256 hashes.
- The firewall helper limits the renderer port to the local subnet and the Tailscale CGNAT range. Never forward it to the Internet.
- `uninstall.sh --purge` removes config, paired devices and the Chrome profile.

## Build the APK from source

```bash
./scripts/build-apk.sh
```

The script uses `aapt`, `javac`, `d8`, `zipalign` and `apksigner` directly (no Gradle). It compiles Java 8 bytecode for `minSdkVersion 19`, `targetSdkVersion 23`, `compileSdkVersion 31`, signs with a generated v1+v2 key (`android/keystore/legacy-companion.jks`, created on first build), and writes `dist/DashHubLegacyCompanion.apk` with its SHA-256. When `~/.config/dashhub-legacy-companion/config.json` exists (or `DASHHUB_LEGACY_HOST`, `DASHHUB_LEGACY_PORT`, `DASHHUB_LEGACY_PAIR_CODE` are set), the APK embeds those defaults.

Verify the result:

```bash
apksigner verify --verbose --min-sdk-version 19 dist/DashHubLegacyCompanion.apk
aapt dump badging dist/DashHubLegacyCompanion.apk
```

## Tests

```bash
cd server
node --test test/*.test.mjs
```

- `test/unit.test.mjs`: config clamping, pairing/token hashing, rate limiting, touch validation, MJPEG hub throttling, keepalive and touch boost.
- `test/e2e.test.mjs`: launches the real service and headless Chrome against a running DashHub (`DASHHUB_LEGACY_DASHHUB_URL`), pairs a device, checks the `1024x600` JPEG, reads the MJPEG stream and posts a touch event. It skips automatically when DashHub is not reachable; `DASHHUB_LEGACY_SKIP_E2E=1` disables it.

## Uninstall

```bash
./uninstall.sh          # stops service, removes app copy and firewall rule; keeps config/devices
./uninstall.sh --purge  # also removes config, paired devices and Chrome profile
```

## Troubleshooting

- **Tablet cannot connect:** confirm the renderer is listening (`curl http://PC-IP:41080/health` from another device) and that the firewall allows the port. Re-run `sudo ./scripts/allow-renderer-firewall.sh 41080`.
- **`/health` shows `pageLoaded:false`:** check that `dashhubUrl` opens the dashboard from the PC and that its host address is allowed in DashHub (`Settings -> Devices`). The renderer retries every 3 s.
- **APK stuck on "Pairing with PC..." / "Not paired":** the pairing code changed; long-press and enter the code from `config.json`. After repeated wrong attempts, wait one minute for the rate limiter.
- **No touch response:** long-press -> check **Send touches to the PC**. The screen address in DashHub also needs control permission.
- **PC asleep:** the tablet keeps the last frame and retries every 1.2 s; it reconnects automatically when the PC wakes.

## Limitations

- The tablet decodes one JPEG per frame in software; very old hardware may stay near 5-10 fps. Lower `fps` and `quality` if needed. H.264 is not included in this first version.
- No audio is played on the tablet; the renderer mutes Chrome audio.
