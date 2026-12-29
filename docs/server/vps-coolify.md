---
title: VPS and Coolify
description: Run DashHub Server on a remote server, with or without Coolify.
order: 40
---

# VPS and Coolify

**On a remote server, your screens at home go through a linked PC.** A VPS cannot see your home network, so it finds no TV to cast to. Behind Docker's bridge network it also sees every device at the same address, so it cannot tell your screens apart. Pair the screens at home to a linked PC on your network and set them to the server's pages: the PC shows them and passes the presses on. The server's editor says so at the top of Settings, Server when it detects this setup.

A VPS that reaches your home network through a VPN such as WireGuard can cast directly. Set `DASHHUB_SECOND_ADDRESS` to its address on that network, for example `192.168.1.200`. The server then publishes both ports on it, gives it to the devices at home and searches that network for TVs.

Use `docker-compose-coolify.yaml`. It builds from source, uses bridge networking and publishes both ports only on the private IPv4 address set in `DASHHUB_ADDRESS` (for example the host's Tailscale address) and on `DASHHUB_SECOND_ADDRESS` if set. In this file, each variable holds one address.

- **Coolify.** Choose Docker Compose, use `/` as the base directory and `/docker-compose-coolify.yaml` as the Compose location, set `DASHHUB_ADDRESS`, and `DASHHUB_SECOND_ADDRESS` if needed, then deploy.
- **Any other remote Docker host.** Set the same variable in `.env` and run `docker compose -f docker-compose-coolify.yaml up -d --build`.

Do not add a public HTTP reverse proxy or a generated domain: the editor and the linked PCs use DashHub's own TLS, and a request that went through a proxy never opens the editor. Clients must reach the private address. Keep both ports private and check the host's firewall and VPN rules.

On such a host, Settings, Devices marks the shared address (for example `10.0.13.1`): allowing it would allow every device that reaches the server, so per-device rights would mean nothing. A screen opened through it is told the same thing. Linked PCs are not affected: they prove who they are with their certificate.
