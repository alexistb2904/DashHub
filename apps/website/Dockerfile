# Build from the repository root: docker build -f apps/website/Dockerfile .
# The build turns some folders of docs/ into the pages at /developers. Dockerfile.dockerignore lists them.
# The landing page embeds the real Hub and editor, built from apps/ui and apps/website/demo in the demo stage.
# The manifest stage reads every extension from plugins/ through the real server, so the demo editor lists
# the same widgets, actions and settings as the app. If it fails, the demo keeps the committed copy.

FROM python:3.12-slim AS manifest
WORKDIR /src
COPY apps/server/requirements.txt apps/server/
RUN pip install --no-cache-dir -r apps/server/requirements.txt
COPY apps/server apps/server
COPY plugins plugins
COPY apps/website/demo/capture apps/website/demo/capture
COPY apps/desktop/src-tauri/tauri.conf.json apps/desktop/src-tauri/
RUN mkdir /out && (python apps/website/demo/capture/gen-manifest.py /out/manifest.en.json || cp apps/website/demo/capture/*.json /out/)

FROM node:24-slim AS base
RUN npm install -g pnpm@10.11.0
WORKDIR /src

FROM base AS demo
COPY apps/ui/package.json apps/ui/pnpm-lock.yaml apps/ui/
RUN cd apps/ui && pnpm install --frozen-lockfile
COPY apps/ui apps/ui
COPY HUB_CREATOR.md THEME_CREATOR.md ./
COPY apps/website/demo apps/website/demo
COPY apps/server/dashhub/assets/themes.json apps/server/dashhub/assets/
COPY apps/website/public/logo.svg apps/website/public/
COPY plugins plugins
COPY --from=manifest /out/ apps/website/demo/capture/
RUN cd apps/ui && pnpm site

FROM base AS deps
COPY apps/website/package.json apps/website/pnpm-lock.yaml apps/website/
RUN cd apps/website && pnpm install --frozen-lockfile --prod

FROM base AS build
COPY apps/website/package.json apps/website/pnpm-lock.yaml apps/website/
RUN cd apps/website && pnpm install --frozen-lockfile
COPY apps/website apps/website
COPY docs docs
COPY --from=demo /src/apps/website/demo/dist/assets apps/website/public/assets
COPY --from=demo /src/apps/website/demo/dist/hub.html /src/apps/website/demo/dist/editor.html /src/apps/website/demo/dist/widget.html apps/website/public/demo/
# Forms are refused behind the HTTPS proxy unless the build knows the public address.
ARG PUBLIC_URL
ARG OLD_PUBLIC_URL
RUN test -n "$PUBLIC_URL" || (echo "PUBLIC_URL must be available at build time, or every form on the site fails." && exit 1)
RUN cd apps/website && pnpm build

FROM node:24-slim
# glibc otherwise keeps the large blocks sharp frees after each picture. The trailing underscores are part of the names.
ENV NODE_ENV=production PORT=3000 MALLOC_TRIM_THRESHOLD_=1048576 MALLOC_MMAP_THRESHOLD_=4194304
WORKDIR /app
COPY --from=deps /src/apps/website/node_modules node_modules
COPY --from=build /src/apps/website/package.json ./
COPY --from=build /src/apps/website/build build
COPY --from=build /src/apps/website/drizzle drizzle
# The link preview of a listing is drawn with its title: these cover the alphabets and emojis the site's font lacks.
RUN apt-get update && apt-get install -y --no-install-recommends fontconfig-config fonts-dejavu-core fonts-wqy-microhei fonts-noto-color-emoji && rm -rf /var/lib/apt/lists/*
RUN mkdir -p /app/uploads && chown node:node /app/uploads
USER node
EXPOSE 3000
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s CMD node -e "fetch('http://127.0.0.1:'+process.env.PORT+'/robots.txt').then(r=>process.exit(r.ok?0:1),()=>process.exit(1))"
CMD ["node_modules/.bin/react-router-serve", "build/server/index.js"]
