---
title: Update the server
description: Update DashHub Server with Docker, Coolify or systemd.
order: 160
---

# Update the server

The server has its own version, released apart from the desktop apps. Its editor shows it in Settings, Updates ("DashHub Server 0.1.0"), checks for a new one at start and then every day, and shows its notes. It never updates itself: the host does.

With the published image:

```sh
docker compose pull
docker compose up -d
```

Built from the checkout (the root `docker-compose.yaml` or Coolify), check out the new version and build again:

```sh
git fetch --tags
git checkout server-v0.1.16
docker compose up -d --build
```

Without Docker:

```sh
cd /opt/dashhub
sudo git fetch --tags
sudo git checkout server-v0.1.16
sudo .venv/bin/pip install -r apps/server/requirements.txt
cd web && sudo corepack pnpm install --frozen-lockfile && sudo corepack pnpm build && cd ..
sudo systemctl restart dashhub-server
```

The data stays where it is in every case.
