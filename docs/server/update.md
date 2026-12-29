---
title: Update the server
description: Update DashHub Server with Docker, Coolify or systemd.
order: 160
---

# Update the server

The server has its own version, released apart from the desktop apps. Its editor shows it in **Settings → Updates**, checks for a new one at start and then every day, and shows its notes. It never updates itself: the host does. Your data stays where it is in every case.

For a build from source, replace `<version>` by the number of the [release](https://github.com/alexistb2904/DashHub/releases) you want.

## With the published image

```sh
docker compose pull
docker compose up -d
```

## Built from a checkout

This is for the root `docker-compose.yaml` and Coolify. Check out the new version and build again:

```sh
git fetch --tags
git checkout 'server-v<version>'
docker compose up -d --build
```

## Without Docker

```sh
cd /opt/dashhub
sudo git fetch --tags
sudo git checkout 'server-v<version>'
sudo .venv/bin/pip install -r apps/server/requirements.txt
(cd apps/ui && sudo corepack pnpm install --frozen-lockfile && sudo corepack pnpm build)
sudo systemctl restart dashhub-server
```

**Coming from DashHub Server 0.1.16 or older:** the folders of the repository moved, and the service still starts in the old one. Once, before the last line, run:

```sh
sudo python3 tools/migrate.py --apply
sudo systemctl daemon-reload
```

Without `--apply`, the script only shows what it would do. [Move to the new folders](migrate-folders.md) explains it.
