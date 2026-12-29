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

For the root `docker-compose.yaml`, check out the new version and build again:

```sh
git fetch --tags
git checkout 'server-v<version>'
docker compose up -d --build
```

If you started it with `docker-compose-coolify.yaml`, name the file again: `docker compose -f docker-compose-coolify.yaml up -d --build`. In Coolify, deploy the resource again: it builds the branch or the tag set there.

## Without Docker

If you come from DashHub Server 0.1.16 or older, the [install script](migrate-folders.md#with-the-installer) can do this update for you. By hand:

1. Get the new version:

    ```sh
    cd /opt/dashhub
    sudo git fetch --tags
    sudo git checkout 'server-v<version>'
    ```

2. Only if you come from DashHub Server 0.1.16 or older, once. The folders of the repository moved, and the service still starts in the old one:

    ```sh
    sudo python3 tools/migrate.py --apply
    sudo systemctl daemon-reload
    ```

    Without `--apply`, the script only shows what it would do. [Move to the new folders](migrate-folders.md) explains it.

3. Install and build:

    ```sh
    sudo .venv/bin/pip install -r apps/server/requirements.txt
    (cd apps/ui && sudo corepack pnpm install --frozen-lockfile && sudo corepack pnpm build)
    ```

4. Restart:

    ```sh
    sudo systemctl restart dashhub-server
    ```
