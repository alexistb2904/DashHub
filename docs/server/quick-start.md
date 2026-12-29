---
title: Start DashHub Server in 10 minutes
description: Run DashHub Server on a Raspberry Pi, a NAS or a Linux machine with Docker.
order: 20
---

# Start DashHub Server in 10 minutes

You need a Linux machine with Docker on your home network. The published image runs on amd64 and arm64, so a Raspberry Pi 4 or 5 works.

1. Get the Compose file of the published image and start it:

   ```sh
   mkdir dashhub && cd dashhub
   curl -O https://raw.githubusercontent.com/alexistb2904/DashHub/main/deploy/docker/compose.yaml
   docker compose up -d
   docker compose logs dashhub
   ```

   Change `TZ: Europe/Paris` in `compose.yaml` first if you live elsewhere. Schedules and automations follow it.

   If `curl` gets a 404 or `docker compose` can't pull the image, no server release is out yet. Use [Build it yourself](#build-it-yourself) below instead, then come back to step 2.

2. The log shows the two addresses and a setup code:

   ```
   DashHub server is running.
     Screens and Cast: http://192.168.1.20:8770/
     Editor:           https://192.168.1.20:8771/edit
     Root certificate (DashHub server CA) fingerprint, SHA-256: 5c9f2e…
     First time: open the editor and enter this setup code: FAM8-2W2N-4QAS
   ```

3. Open the editor address from any device on your network. The browser warns about the certificate the first time, because it comes from the server's own authority. In the certificate details, choose the top certificate of the chain, named "DashHub server CA", and check that its SHA-256 fingerprint matches the one in the log. Then continue. Enter the setup code and choose a password of 10 characters or more. The editor starts in your browser's language.

4. In the editor, Settings, Server shows three first steps. Each one ticks itself once it is done, and the list stays until all three are done or you hide it:
   1. **Link a PC and copy its pages.** See [Move my pages to the server](#move-my-pages-to-the-server).
   2. **Add a screen.** Scan the QR code or open the screens' address on a phone, a tablet or a TV browser, then allow it in Settings, Devices.
   3. **Check the time zone.** The server shows the zone it runs on. Press "It's right" if it is, or change `TZ` in `compose.yaml` and run `docker compose up -d` again.

The file uses host networking, because Cast needs it to find your TVs. If host networking isn't available (Docker Desktop on Windows or macOS, some NAS systems), use `deploy/docker/compose.bridge.yaml` instead and read [Docker networking and Cast](#docker-networking-and-cast).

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
