---
title: Server security and password
description: How the server protects its editor, and how to reset a forgotten password.
order: 100
---

# Server security and password

- **The editor is HTTPS only**, behind an admin password. Screens use plain HTTP on the first port and never open the editor. Opening `/edit` over HTTP redirects to the HTTPS login.
- **The first password needs a setup code** printed in the server's log and saved in `server/setup-code.txt` of the data folder (`/data` in Docker, `/var/lib/dashhub` with systemd) until it is used.
- **Administration is allowed from private networks and Tailscale only** (`DASHHUB_ADMIN_FROM=lan`). Loopback is not trusted on its own, and a request that went through an HTTP reverse proxy (it carries `Forwarded`, `X-Forwarded-For` or `X-Real-IP`) never opens the editor, wherever the proxy runs. Only `DASHHUB_ADMIN_FROM=any` lifts this. Behind a proxy, every visitor then shares its address, and so its limit of failed sign-ins.
- **PCs pair explicitly** with a link that holds a single-use code (valid 10 minutes) and the fingerprint of the server's certificate. The PC refuses a server whose certificate doesn't match.
- **Transport is TLS with mutual authentication.** The server has its own small certificate authority. At pairing, it signs a certificate for the PC, and from then on both sides prove who they are with standard TLS client certificates (Python `ssl` and `cryptography`, no custom crypto).
- **Admin, display and control are separate.** Screens get "Display only" or "Display and control". The editor needs an admin session. A linked PC only receives actions it allows.
- **The PC decides.** Each PC keeps its own rights in its own data folder and checks every request. The server only sees a copy and has no way to change it. Removing a PC on the server revokes its certificate, and the PC stops at once.
- **No remote shell.** A server can never send a command line. A PC may approve a few named commands itself ("Backup", "Open the NAS"), and the server can only ask for one of those by name.

## Forgot the password

```sh
docker compose exec dashhub python -m dashhub --server admin reset
```

Without Docker:

```sh
cd /opt/dashhub/apps/server
sudo -u dashhub DASHHUB_DATA=/var/lib/dashhub /opt/dashhub/.venv/bin/python -m dashhub --server admin reset
```

The command erases the password and every session and prints a new setup code. The running server takes it at once: open the editor and enter the code. The code stays valid after a restart until it is used. `admin sessions` only signs out every browser.
