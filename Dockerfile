# DashHub Server: the same engine as the desktop app, without a screen, for a home lab running day and night.
# Build: docker build -t dashhub-server .
# Run:   docker compose -f packaging/docker/compose.yaml up -d   (see docs/SERVER.md)

FROM node:22-slim AS web
WORKDIR /src/web
RUN corepack enable && corepack prepare pnpm@10 --activate
COPY web/package.json web/pnpm-lock.yaml ./
RUN pnpm install --frozen-lockfile
COPY web/ ./
# The prompts the editor hands to the owner's AI.
COPY HUB_CREATOR.md THEME_CREATOR.md ../
RUN pnpm build

FROM python:3.12-slim AS app
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONNODEBUGRANGES=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    DASHHUB_MODE=server \
    DASHHUB_DATA=/data \
    DASHHUB_PORT=8770 \
    DASHHUB_TLS_PORT=8771
WORKDIR /app
COPY server/requirements.txt server/requirements.txt
RUN apt-get update && apt-get install -y --no-install-recommends gcc libc6-dev \
    && pip install -r server/requirements.txt \
    && apt-get purge -y --auto-remove gcc libc6-dev && rm -rf /var/lib/apt/lists/*
COPY server/ server/
COPY plugins/ plugins/
# The base image leaves Python's own library uncompiled. Compiled here, each start takes a quarter of the time and 7 MB less.
RUN python -m compileall -q -j 0 -x '/(ensurepip|idlelib|lib2to3|pydoc_data|tkinter|turtledemo)/|/test_' /usr/local/lib/python3.12 server plugins
COPY desktop/src-tauri/tauri.conf.json desktop/src-tauri/tauri.conf.json
COPY --from=web /src/web/dist web/dist
COPY LICENSE packaging/licenses.py /tmp/licenses/packaging/
RUN --mount=type=bind,from=web,source=/src/web,target=/src/web \
    mkdir -p /tmp/licenses/server && cp server/requirements.txt /tmp/licenses/server/ \
    && python /tmp/licenses/packaging/licenses.py /app/licenses --web /src/web --no-desktop \
    && cp /tmp/licenses/packaging/LICENSE /app/LICENSE && rm -rf /tmp/licenses
RUN useradd --system --uid 1000 --home-dir /data --shell /usr/sbin/nologin dashhub \
    && mkdir -p /data && chown dashhub:dashhub /data
USER dashhub
VOLUME ["/data"]
EXPOSE 8770 8771
# Without a Python here: starting one every 30 seconds took more processor time than the server itself.
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD ["bash", "-c", "exec 3<>/dev/tcp/127.0.0.1/$DASHHUB_PORT && printf 'GET /healthz HTTP/1.0\\r\\nHost: 127.0.0.1:%s\\r\\n\\r\\n' $DASHHUB_PORT >&3 && read -r _ code _ <&3 && [ \"$code\" = 200 ]"]
STOPSIGNAL SIGTERM
WORKDIR /app/server
ENTRYPOINT ["python", "-m", "dashhub", "--server"]
