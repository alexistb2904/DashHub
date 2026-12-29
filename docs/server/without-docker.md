---
title: Install the server without Docker
description: Run DashHub Server from a checkout with systemd.
order: 150
---

# Install the server without Docker

You need a Linux machine with Git, Python 3.11 or newer and Node 22. On Debian, Ubuntu and Raspberry Pi OS, also install what Python needs to make its environment and to build a package that is not ready-made for every machine, such as an ARM one:

```sh
sudo apt install python3-venv python3-dev gcc
```

Then:

```sh
sudo useradd --system --home /var/lib/dashhub dashhub
sudo git clone https://github.com/alexistb2904/DashHub /opt/dashhub
cd /opt/dashhub
sudo python3 -m venv .venv
sudo .venv/bin/pip install -r apps/server/requirements.txt
(cd apps/ui && sudo corepack pnpm install --frozen-lockfile && sudo corepack pnpm build)
sudo cp deploy/linux/dashhub-server.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now dashhub-server
journalctl -u dashhub-server -f
```

The log shows the addresses and a setup code. Continue with step 2 of [Start DashHub Server in 10 minutes](quick-start.md).

The service runs as the `dashhub` user with its data in `/var/lib/dashhub`, restarts after a crash and stops cleanly on shutdown.

To update it later, see [Update the server](update.md#without-docker). If you installed it before the folders of the repository moved, the first update needs one more step, which the install script can do: see [Move to the new folders](migrate-folders.md#server-with-systemd).
