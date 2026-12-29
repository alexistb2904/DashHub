---
title: Server settings
description: The environment variables and ports of DashHub Server.
order: 120
---

# Server settings

| Variable | Default | What it does |
| --- | --- | --- |
| `DASHHUB_MODE` | `server` in the image | `server` turns on the server mode. `--server` does the same. |
| `DASHHUB_DATA` | `/data` in the image, `data/` in a checkout | Where everything is stored. |
| `DASHHUB_PORT` | `8770` | Port for screens and Cast (HTTP). |
| `DASHHUB_TLS_PORT` | port + 1 | Port for the editor and linked PCs (HTTPS). |
| `DASHHUB_ADDRESS` | detected | The address screens and PCs use. Set it on a bridge network or when the server has several addresses. List several with commas: each device gets the one closest to its own address. The default is the one the server itself uses on its network, or the first of the list. |
| `DASHHUB_SECOND_ADDRESS` | none | Only in `docker-compose-coolify.yaml`: a second private address of the host on which both ports are published. See [VPS and Coolify](vps-coolify.md). |
| `DASHHUB_HOSTS` | none | Other names that reach the server, comma-separated, such as `dashhub.home.arpa` or a Tailscale name. They go into its certificate and its list of accepted hosts. `docker-compose-coolify.yaml` does not pass this one: add it there. |
| `DASHHUB_ADMIN_FROM` | `lan` | Where the editor can be opened: `lan` (private networks and Tailscale), `local` (this machine only) or `any`. |
| `DASHHUB_BIND` | `0.0.0.0` | Address the server listens on. |
| `TZ` | `Europe/Paris` in the Compose files, UTC in the image without it, the machine's own zone without Docker | Time zone of schedules and automations. Set it to yours. |
