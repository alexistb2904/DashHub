# DashHub OCR pack

This first-party optional extension lives in the DashHub repository but is
**not** in the default installer or Python server. Release targets each build a
native, self-contained worker with PyInstaller. The server invokes one process
over stdin/stdout only after the user has installed the pack and a plugin with
screen-capture permission requests OCR. The worker does not need an internet
connection and never sends screen data over the network.

## Build locally

Use a clean Python 3.11+ environment for this native pack; on Linux/macOS:

```sh
python3 -m venv .venv-ocr
.venv-ocr/bin/python external-plugins/ocr/build.py install
.venv-ocr/bin/python external-plugins/ocr/build.py build --out dist-ocr
```

On Windows use `.venv-ocr\Scripts\python.exe`. The two commands install the pinned
dependencies and build/smoke-test the runtime. RapidOCR 1.4.4 is installed from its
pinned wheel with its SHA-256 and without automatic dependencies. The required
OpenCV module comes from `opencv-python-headless`, not the upstream wheel's
declared GUI package. Do not install both wheels into the same environment.
Release builds check the three pinned model hashes and test the unpacked ZIP,
not only the build directory.

## Release signing

Generate a distinct private key **outside the repository**, for example:

```sh
umask 077
openssl genpkey -algorithm ED25519 -out /secure/location/dashhub-ocr.pem
openssl pkey -in /secure/location/dashhub-ocr.pem -pubout -outform DER |
  tail -c 32 | openssl base64 -A
```

Store the PEM as the GitHub Actions secret `DASHHUB_OCR_SIGNING_PRIVATE_KEY`.
Store the raw public key command output as the GitHub Actions repository
variable `DASHHUB_OCR_PUBLIC_KEY`. Never commit the private key. The public key,
release repository (`DASHHUB_RELEASES_REPO` if configured), and Tauri version
are embedded into the base server build. If the public-key variable is unset,
the base app still builds but no OCR pack is published or offered for download.
A configured public key with a missing/mismatched private key blocks OCR
publication. Keep the public key stable across compatible releases.

For each release tag, assets `dashhub-ocr-<platform>-<arch>.zip`, its JSON
manifest, and that manifest's detached Ed25519 signature are uploaded to the
draft for the exact release version before `latest.json`. The pack command is
`dashhub-ocr` (Windows has `.exe`). Do not rename or replace assets on an
already published tag.

The JSON signature is Base64 of the raw 64-byte Ed25519 signature over the
unchanged UTF-8 manifest bytes. The manifest authenticates the archive size
and SHA-256, OS, architecture, application version and each extracted file
hash. This signature is separate from Tauri updater and OS code signing.

RapidOCR copyright and license in [LICENSE-RapidOCR.txt](LICENSE-RapidOCR.txt);
runtime licenses and third-party notices travel with the ZIP. Models are
sourced from the pinned upstream RapidOCR wheel, not from end-user downloads.
