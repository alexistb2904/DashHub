---
title: VPS and Coolify
description: Run DashHub Server on a remote server, with or without Coolify.
order: 40
---

# VPS and Coolify

A VPS cannot see your home network, so it finds no TV to cast to. Screens at home go through a [linked PC](link-a-pc.md) on your network: set them to the server's pages, and the PC shows them and passes the presses on.

Both ways below use `docker-compose-coolify.yaml`. It builds from source, uses bridge networking and publishes both ports only on the private IPv4 address set in `DASHHUB_ADDRESS`, for example the host's Tailscale address. In this file, each variable holds one address.

## Deploy with Coolify

1. Choose **Docker Compose**.
2. Use `/` as the base directory and `/docker-compose-coolify.yaml` as the Compose location.
3. Set `DASHHUB_ADDRESS` to the private address.
4. Deploy, then continue with step 2 of [Start DashHub Server in 10 minutes](quick-start.md).

## Deploy on another remote host

1. Get the source:

    ```sh
    git clone https://github.com/alexistb2904/DashHub
    cd DashHub
    ```

2. Write the private address in `.env`, for example `DASHHUB_ADDRESS=100.101.102.103`.
3. Start it:

    ```sh
    docker compose -f docker-compose-coolify.yaml up -d --build
    ```

4. Continue with step 2 of [Start DashHub Server in 10 minutes](quick-start.md).

## Cast through a VPN

A VPS that reaches your home network through a VPN such as WireGuard can cast directly. Set `DASHHUB_SECOND_ADDRESS` to its address on that network, for example `192.168.1.200`. The server then publishes both ports on it too, gives it to the devices at home and searches that network for TVs.

## What must stay private

- **Both ports.** Clients must reach the private address. Check the host's firewall and VPN rules.
- **No public HTTP reverse proxy and no generated domain.** The editor and the linked PCs use DashHub's own TLS, and a request that went through a proxy never opens the editor.
- **The shared address.** Behind Docker's bridge network the server sees every device at the same address, for example `10.0.13.1`, so it cannot tell your screens apart. **Settings → Devices** marks it: allowing it would allow every device that reaches the server, so per-device rights would mean nothing. A screen opened through it is told the same thing. The server's editor also says so at the top of **Settings → Server** when it detects this setup. Linked PCs are not affected: they prove who they are with their certificate.
