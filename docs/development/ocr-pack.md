---
title: OCR pack
description: How the optional OCR program is built, signed, installed and checked.
order: 80
---

# OCR pack

The same repository contains built-in extensions under **plugins/** and the
official separately shipped component under **engines/ocr/**. The latter
is not part of built-in discovery and is never copied into the normal installer.
The Vision API, capture authorization, color/template matching, gauges and
calibration stay in the standard package. OCR runs in its own local worker;
over stdio it receives monitor/region specs and returns results, not images.

## User flow

1. In DashHub, open **Settings → Vision → Check availability**. This explicitly
   looks up signed metadata for the exact installed version and architecture
   (for example **v0.3.3**, **windows-x64**), not the latest release.
2. If available, DashHub shows the size. **Install OCR** downloads the optional
   component without administrator rights or a system Python installation.
3. Restarting app or worker uses the verified local pack, including offline.
   Merely enabling an OCR-capable extension cannot trigger installation. A
   newer DashHub release may require its own compatible pack; the old version's
   files are not automatically deleted, so they can be used after rollback.

Only authenticated GitHub Release assets are accepted. DashHub checks the
Ed25519 signature, version, OS, architecture, expected filenames and both the
archive hash and individual file hashes; it rejects untrusted entries. Downloads
and extraction stage in user data, and an interrupted or invalid download
does not replace a working pack. No recognition frames are uploaded, and no
downloaded Python package is installed via the user's system pip.

## Build

[`engines/ocr/README.md`](https://github.com/alexistb2904/DashHub/blob/main/engines/ocr/README.md) has the commands that build the pack on your machine, and the format of the signed files.

## Release setup

- Generate one Ed25519 key for OCR release metadata, separately from the Tauri
  app updater. Keep the private key out of the repo and restrict access to
  trusted release workflows. Example using OpenSSL:

  ~~~sh
  umask 077
  openssl genpkey -algorithm ED25519 -out dashhub-ocr-release.pem
  openssl pkey -in dashhub-ocr-release.pem -pubout -outform DER | tail -c 32 | openssl base64 -A
  ~~~

- Add the raw public key printed above to the Actions repository variable
  **DASHHUB_OCR_PUBLIC_KEY**. Add the entire private PEM as the repository
  secret **DASHHUB_OCR_SIGNING_PRIVATE_KEY**. The build embeds only the public key.
  Without the variable the ordinary app release can still be built, but the
  OCR pack is not distributed. With the variable configured, a pack signing
  failure blocks the draft's update artifacts. If rotating the key, build the
  new app release with the new public key; keep previously published assets
  signed with the key embedded in their matching app releases.
- The release workflow attaches the standalone ZIP, a version-specific JSON
  manifest, and its detached signature before the draft is ready to publish.
  Assets use **dashhub-ocr-OS-ARCH** names (for example
  **dashhub-ocr-windows-x64.zip**). Linux and Windows x64, macOS x64 and arm64 are
  intended build targets. The macOS OCR runtime requires macOS 13 or later. An absent asset is shown as unavailable, not silently
  replaced with assets for another OS, architecture, or version. Running the
  workflow does not itself publish a new production release.

## Local verification

Use a dedicated X11 display with only the synthetic HUD. Start without the pack:

~~~sh
python apps/server/benchmarks/bench_vision_hud.py --allow-isolated-display --non-ocr-only --rates 5 20
python tools/checks/verify_vision_bundle.py --isolated-display /path/to/dashhub-server
~~~

For OCR as well, use matching signed build artifacts in a local directory, a
disposable testing key, and the same public key when building the server (or
set **DASHHUB_OCR_PUBLIC_KEY** for a source run). Append **--ocr-assets PATH**
to either command. The fixtures verify and seed the signed pack *after*
validating the no-pack path. They do not publish anything to GitHub. Unit
tests exercise the explicit install route, version and signature mismatch,
download interruption, and archive path/contents validation:

~~~sh
python tools/checks/test_all.py apps/server/tests/screen_vision/test_vision.py apps/server/tests/screen_vision/test_vision_packs.py
~~~

Measure both the standard installer and the separate ZIP on each target OS.
A directory size measured on one build host is not the download size of a
different platform's installer. A real Windows/macOS runtime test is still
needed before publishing those assets.
