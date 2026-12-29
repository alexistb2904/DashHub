---
title: Docker
description: List your containers, read their logs, restart them and see image updates.
order: 570
---

# Docker

Lists your Docker containers with their state, health, CPU and memory, shows their logs, restarts, stops or starts them, and tells you when an image has an update.

1. Turn on **Docker** in **Editor → Extensions**.
2. Leave **Docker host** empty for Docker on the machine that runs DashHub: Docker Desktop on Windows and macOS, or Docker Engine on Linux. On Linux, DashHub's user must be allowed to open `/var/run/docker.sock`, usually by joining the `docker` group. That group is as powerful as root, so prefer a socket proxy (below) on a shared machine.
3. Add the **Docker containers** widget. Tap it to see every container, with **Restart**, **Stop** and **Start**. Restart and Stop ask for a second tap.

**Logs** shows the last 200 lines of a container and adds the new ones while it is open. Logs can hold private details, so view-only screens can't read them. A container whose logging driver sends its logs elsewhere may have none to show.

Twice a day, Docker asks the registry of each image if its tag now points to another image. Containers with an update are marked in the widget, and **Check for updates** asks again right away. DashHub never installs an update: pull the image and recreate the container the way you made it, for example with `docker compose pull` then `docker compose up -d`. Images that need a sign-in, that you built yourself or that are pinned to a digest can't be checked. To stop asking the registries, turn off **Look for image updates**. For buttons and automations: `docker.updates`, `docker.unhealthy`, `docker.stopped`…

For Docker on another machine, enter its address, like `tcp://192.168.1.10:2375`. Docker on a TCP port has no password: anyone who can reach that port controls the machine, so only use it on your home network, ideally through a socket proxy. TLS client certificates aren't supported.

Restarting, stopping and starting are marked as sensitive: on a page you import, these buttons stay off until you approve them.

## DashHub Server in Docker

The server's container sees the host's Docker only if you give it the socket. Add to the `dashhub` service in your compose file:

```yaml
volumes:
    - dashhub-data:/data
    - /var/run/docker.sock:/var/run/docker.sock:ro
group_add:
    - "999" # the docker group's id on the host: getent group docker | cut -d: -f3
```

The container runs as user 1000, which is why it needs the docker group. `:ro` keeps the socket file from being replaced, but it does **not** make Docker read-only: whoever opens the socket can still restart, stop or create containers. To really limit what DashHub can do, put a socket proxy between them, such as [tecnativa/docker-socket-proxy](https://github.com/Tecnativa/docker-socket-proxy), and set **Docker host** to the proxy's address:

```yaml
docker-proxy:
    image: tecnativa/docker-socket-proxy
    restart: unless-stopped
    environment:
        CONTAINERS: 1
    volumes:
        - /var/run/docker.sock:/var/run/docker.sock:ro
    ports:
        - 127.0.0.1:2375:2375
```

With the root `docker-compose.yaml` (host networking), **Docker host** is then `tcp://127.0.0.1:2375`. This proxy only lets DashHub read the containers and their logs. To look for updates, also set `IMAGES: 1` and `DISTRIBUTION: 1`. For the Restart, Stop and Start buttons, also set `POST: 1`, `ALLOW_RESTARTS: 1`, `ALLOW_STOP: 1` and `ALLOW_START: 1`. If the proxy blocks one of these buttons, DashHub shows "Docker refused it" with a hint about the proxy.
