---
title: Start DashHub Server in 10 minutes
description: Run DashHub Server on a Raspberry Pi, a NAS or a Linux machine with Docker.
order: 20
---

# Start DashHub Server in 10 minutes

You need a Linux machine with [Docker](https://docs.docker.com/engine/install/) on your home network. The published image runs on amd64 and arm64, so a Raspberry Pi 4 or 5 works.

1. Get the Compose file of the published image:

    ```sh
    mkdir dashhub && cd dashhub
    curl -O https://raw.githubusercontent.com/alexistb2904/DashHub/main/deploy/docker/compose.yaml
    ```

    If you don't live in the `Europe/Paris` time zone, change `TZ: Europe/Paris` in `compose.yaml`. Schedules and automations follow it.

    Then start the server and read its log:

    ```sh
    docker compose up -d
    docker compose logs dashhub
    ```

2. The log shows the two addresses and a setup code:

    ```
    DashHub server is running.
      Version:          0.1.16
      Screens and Cast: http://192.168.1.20:8770/
      Editor:           https://192.168.1.20:8771/edit
      Root certificate (DashHub server CA) fingerprint, SHA-256: 5c9f2e…
      First time: open the editor and enter this setup code: FAM8-2W2N-4QAS
      (also saved in /data/server/setup-code.txt)
    ```

3. Open the editor address from any device on your network. The browser warns about the certificate the first time, because it comes from the server's own authority. In the certificate details, choose the top certificate of the chain, whose name starts with "DashHub server CA", and check that its SHA-256 fingerprint matches the one in the log. Then continue. Enter the setup code and choose a password of 10 characters or more. The editor starts in your browser's language.

4. In the editor, Settings, Server shows three first steps. The first two tick themselves once done, the time zone when you confirm it. The list stays until all three are done or you hide it:
    1. **Link a PC and copy its pages.** See [Move my pages to the server](move-pages.md).
    2. **Add a screen.** Scan the QR code or open the screens' address on a phone, a tablet or a TV browser, then allow it in Settings, Devices.
    3. **Check the time zone.** The server shows the zone it runs on. Press "It's right" if it is, or change `TZ` in `compose.yaml` and run `docker compose up -d` again.

The file uses host networking, because Cast needs it to find your TVs. If host networking isn't available (Docker Desktop on Windows or macOS, some NAS systems), save [compose.bridge.yaml](https://raw.githubusercontent.com/alexistb2904/DashHub/main/deploy/docker/compose.bridge.yaml) as `compose.yaml` instead, set `DASHHUB_ADDRESS` in it to the address of the host, and read [Docker networking and Cast](networking-cast.md).

Data lives in the `dashhub-data` volume (`/data` in the container): settings, profiles, the admin password hash, the certificate authority and the linked PCs. Back up that volume to keep everything.

## Build it yourself

To build the image from the source instead of pulling it, for example to test a branch:

```sh
git clone https://github.com/alexistb2904/DashHub
cd DashHub
docker compose up -d --build
docker compose logs dashhub
```

The root `docker-compose.yaml` builds from the checkout with host networking. Run `docker compose up -d --build` again after pulling changes. The named data volume is kept.
