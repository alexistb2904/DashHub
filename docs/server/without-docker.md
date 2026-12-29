---
title: Install the server without Docker
description: Run DashHub Server from a checkout with systemd.
order: 150
---

# Install the server without Docker

From a checkout on a Linux machine with Python 3.11 or newer and Node 22:

```sh
sudo useradd --system --home /var/lib/dashhub dashhub
sudo git clone https://github.com/alexistb2904/DashHub /opt/dashhub
cd /opt/dashhub
sudo python3 -m venv .venv
sudo .venv/bin/pip install -r apps/server/requirements.txt
cd web && sudo corepack pnpm install --frozen-lockfile && sudo corepack pnpm build && cd ..
sudo cp deploy/linux/dashhub-server.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now dashhub-server
journalctl -u dashhub-server -f
```

The service runs as the `dashhub` user with its data in `/var/lib/dashhub`, restarts after a crash and stops cleanly on shutdown.
