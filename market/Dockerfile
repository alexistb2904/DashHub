# Build from the repository root: docker build -f market/Dockerfile .
# The landing page embeds the real Hub and editor, built from web/ and market/demo in the demo stage.
# The manifest stage reads every extension from plugins/ through the real server, so the demo editor lists
# the same widgets, actions and settings as the app. If it fails, the demo keeps the committed copy.

FROM python:3.12-slim AS manifest
WORKDIR /src
COPY server/requirements.txt server/
RUN pip install --no-cache-dir -r server/requirements.txt
COPY server server
COPY plugins plugins
COPY market/demo/capture market/demo/capture
COPY desktop/src-tauri/tauri.conf.json desktop/src-tauri/
RUN mkdir /out && (python market/demo/capture/gen-manifest.py /out/manifest.en.json || cp market/demo/capture/*.json /out/)

FROM node:24-slim AS base
RUN npm install -g pnpm@10.11.0
WORKDIR /src

FROM base AS demo
COPY web/package.json web/pnpm-lock.yaml web/
RUN cd web && pnpm install --frozen-lockfile
COPY web web
COPY HUB_CREATOR.md THEME_CREATOR.md ./
COPY market/demo market/demo
COPY market/public/logo.svg market/public/
COPY plugins plugins
COPY --from=manifest /out/ market/demo/capture/
RUN cd web && pnpm site

FROM base AS deps
COPY market/package.json market/pnpm-lock.yaml market/
RUN cd market && pnpm install --frozen-lockfile --prod

FROM base AS build
COPY market/package.json market/pnpm-lock.yaml market/
RUN cd market && pnpm install --frozen-lockfile
COPY market market
COPY --from=demo /src/market/demo/dist/assets market/public/demo/assets
COPY --from=demo /src/market/demo/dist/media market/public/demo/media
COPY --from=demo /src/market/demo/dist/hub.html /src/market/demo/dist/editor.html /src/market/demo/dist/widget.html market/public/demo/
# Forms are refused behind the HTTPS proxy unless the build knows the public address.
ARG PUBLIC_URL
RUN test -n "$PUBLIC_URL" || (echo "PUBLIC_URL must be available at build time, or every form on the site fails." && exit 1)
RUN cd market && pnpm build

FROM node:24-slim
ENV NODE_ENV=production PORT=3000
WORKDIR /app
COPY --from=deps /src/market/node_modules node_modules
COPY --from=build /src/market/package.json ./
COPY --from=build /src/market/build build
COPY --from=build /src/market/drizzle drizzle
RUN mkdir -p /app/uploads && chown node:node /app/uploads
USER node
EXPOSE 3000
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s CMD node -e "fetch('http://127.0.0.1:'+process.env.PORT+'/robots.txt').then(r=>process.exit(r.ok?0:1),()=>process.exit(1))"
CMD ["node_modules/.bin/react-router-serve", "build/server/index.js"]
