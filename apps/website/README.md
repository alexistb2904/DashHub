# DashHub website and extension marketplace

The site at the root is the DashHub landing page. `/extensions` is the marketplace: a catalog of extensions, one page per extension, sign-in with GitHub or Discord, likes, comments, submissions and an admin area. `/profiles`, `/themes` and `/widgets` hold the profiles, themes and widgets that people share.

It's a React Router app rendered on the server, with PostgreSQL through Drizzle. The database isn't part of the image: you point it at your own.

## How it works

- **Submissions.** An author signs in, fills in the form and points it at a public GitHub or GitLab repository. The first submission waits in the review queue until a moderator publishes it.
- **Versions come from Git tags.** Every 30 minutes the server reads each repository's tags. A tag that looks like a version (`v1.2.0`, `1.2.0`) and holds a valid `dashhub.json` at the root becomes a version. Later tags appear without another review. With a `GITHUB_TOKEN`, an app that checks for updates also makes the server read again the repositories it last read over 5 minutes ago. Deleting a tag removes the version.
- **Compatibility.** `dashhub.json` says which DashHub version the extension was built on. The site compares it with the list of breaking API changes in `docs/plugin-api-breaks.json` (read from the main branch on GitHub) and warns people when the latest version won't run on their DashHub, pointing them at the newest one that will.
- **Install.** The Install button opens `dashhub://install/<name>`. The desktop app reads `/api/v1/extensions/<name>` and downloads the tag from `/api/v1/extensions/<name>/download/<tag>`, which counts the download and redirects to the GitHub or GitLab zip.
- **Updates.** The app records the tag it installed. At startup, then every 15 minutes, it asks `/api/v1/updates?dashhub=<version>&have=<name>@<tag>,...` which extensions have a newer release that fits its DashHub version, then offers them in the editor and on the cast screens.
- **DashHub updates.** The desktop app and Companion read `/api/v1/latest.json`, a cached copy of the latest release's updater manifest. The site looks for a new release every 5 minutes at most.
- **Built-in extensions** (`server/extensions/builtin.json`) are listed so people can find them, and are marked as included with DashHub. The site copies that file into the database when it starts. To add one, give it a `description` in Markdown and a picture in `public/shots` if there is one.
- **Extension search.** PostgreSQL keeps a `search` column up to date for each extension and ranks a match in the title or the name first, then the tags, the summary and the description. The words that mean the same thing, in the three languages of the site, are in `server/extensions/search-terms.ts`. The other names of an extension go in its tags.

## Where things are

| Folder | What it holds |
| --- | --- |
| `app/routes` | One file per page or API address, listed in `app/routes.ts` |
| `app/components` | What the pages are made of, by area: `ui` (icons, links), `site`, `home`, `compare`, `docs`, `store`, `forms`, `admin` |
| `app/content` | What the pages list: guides, questions, brands. `discover.ts` holds the comparisons and the phone and Nest Hub guides |
| `app/locales` | Every text, one file per page in `en`, `fr` and `es` |
| `app/styles` | One sheet per area. `market.css`, `store.css` and `landing.css` only import the files of the folder of the same name, in the order of the cascade |
| `server` | Everything that runs on the server only. What every subject uses is at the root (`auth.ts`, `search.ts`, `listing.ts`, `comments.ts`, `api.ts`, `cache.ts`, `env.ts`), the rest by subject: `admin`, `announcements`, `downloads`, `extensions`, `feedback`, `pictures`, `profiles`, `releases`, `repositories`, `seo`, `shares`. `server/db` holds the tables |
| `drizzle` | The database migrations, made by `pnpm db:generate` |
| `demo` | The real Hub and editor on made-up data, built by `apps/ui` and shown on the landing page |
| `scripts` | `demo.mjs` builds the demo, `developer-docs.ts` turns the developer folders of `docs/` into the pages at `/developers` during the build |
| `tests` | The tests |

The tests run on Node without a build step, so a module they reach needs the `.ts` ending on its imports and imports nothing but types from a `.tsx` file.

## Deploy on Coolify

1. Create a PostgreSQL database, version 13 or later (Coolify's own, or any other) and keep its connection string.
2. Create the two OAuth apps:
    - GitHub: Settings, Developer settings, OAuth Apps. Callback URL: `https://<your domain>/auth/github/callback`.
    - Discord: Developer Portal, your application, OAuth2. Redirect: `https://<your domain>/auth/discord/callback`. The site only asks for the `identify` scope.
3. In Coolify, add a resource from this Git repository with the **Docker Compose** build pack:
    - Base directory: `/apps/website`. The image is still built from the whole repository, because the live demo on the landing page needs `apps/ui`, `apps/server` and `plugins`
    - Docker Compose location: `/docker-compose.yaml`
    - Give the `market` service its domain, on port `3000`.

    The pictures the site keeps itself go to `/srv/dashhub-market/uploads` on the server, so they survive redeploys. The site runs as uid 1000, so create that folder once on the server (over SSH, not in the container) before the first deploy:

    ```sh
    sudo mkdir -p /srv/dashhub-market/uploads && sudo chown 1000:1000 /srv/dashhub-market/uploads
    ```

4. Set the environment variables below, then deploy. The server creates and updates its tables on startup.
5. Sign in once with the account listed in `ADMINS`. It becomes admin, and the shield in the top bar opens the admin area.

To build the image by hand, from the repository root:

```sh
docker build -f apps/website/Dockerfile --build-arg PUBLIC_URL=https://<your domain> -t dashhub-market .
docker run -p 3000:3000 --env-file apps/website/.env dashhub-market
```

## Environment variables

| Name | Required | What it's for |
| --- | --- | --- |
| `DATABASE_URL` | yes | PostgreSQL connection string |
| `PUBLIC_URL` | yes | The site's public address, without a trailing slash. Used for canonical links, the sitemap, OAuth callbacks and the API. The Docker build needs it too (as a build variable), or forms are refused behind an HTTPS proxy |
| `OLD_PUBLIC_URL` | no | The site's previous address, when it moved. See [Moving to another domain](#moving-to-another-domain). The Docker build needs it too |
| `GITHUB_CLIENT_ID`, `GITHUB_CLIENT_SECRET` | one of the two providers | GitHub sign-in |
| `DISCORD_CLIENT_ID`, `DISCORD_CLIENT_SECRET` | one of the two providers | Discord sign-in |
| `ADMINS` | yes | Accounts that become admin when they sign in, as `provider:id`, comma separated. GitHub uses the numeric user id (`https://api.github.com/users/<name>` shows it), Discord the user id (Developer Mode, Copy User ID) |
| `GITHUB_TOKEN` | strongly advised | A token with no scope. Without it GitHub allows 60 API requests an hour, which runs out after a few extensions |
| `GITLAB_TOKEN` | no | Only needed if GitLab starts limiting requests |
| `RYBBIT_HOST`, `RYBBIT_SITE_ID` | no | Rybbit analytics. The script loads from `RYBBIT_HOST/api/script.js` |
| `RYBBIT_API_KEY` | no | Lets the admin show Rybbit's numbers: visitors, pages, custom events, funnels and retention. Create it in Rybbit, Settings, API keys |
| `IMGUR_CLIENT_ID` | optional | Sends uploaded logos and pictures to Imgur, without an account. Register an app at api.imgur.com/oauth2/addclient ("Anonymous usage without user authorization"). Without it, or when Imgur refuses a picture, the site keeps it in `UPLOAD_DIR` |
| `UPLOAD_DIR` | optional | Folder for the pictures the site keeps itself, `/app/uploads` in the Docker image. Put it on a persistent volume |
| `OPERATOR_NAME` | advised | Who runs the site, shown in the terms and the privacy policy |
| `CONTACT_EMAIL` | advised | Where people send reports and data requests. `contact@alexistb.com` by default |
| `HOSTING_PROVIDER` | advised | Name, address and phone number of the company that hosts the site, shown in the terms. French law (LCEN) requires it. CloudFive by default |
| `SYNC_MINUTES` | no | How often repositories are read, 30 by default |
| `DASHHUB_REPO` | no | Where DashHub releases are read from, `alexistb2904/DashHub` by default |
| `BREAKS_URL` | no | Where the list of breaking API changes is read from |
| `PORT` | no | 3000 in the image |

The desktop app looks for the marketplace at the address in its `DASHHUB_MARKET` setting (`apps/server/dashhub/extensions/market.py`). Its default must match `PUBLIC_URL`.

## Moving to another domain

The site can answer on its old domain and its new one. `https://getdashhub.app` is the main address, and `https://dashhub.alexistb.com` must stay online for good: Desktop up to 0.5.7, Companion up to 0.3.17 and their extension store, updates and feedback have it built in, and refuse redirects.

1. Give the `market` service both domains in Coolify: `https://getdashhub.app:3000,https://dashhub.alexistb.com:3000`. Check that `https://getdashhub.app/api/v1/latest.json` answers.
2. On Discord, add `https://getdashhub.app/auth/discord/callback` next to the old address.
3. Set `PUBLIC_URL=https://getdashhub.app` and `OLD_PUBLIC_URL=https://dashhub.alexistb.com`, both available at build time, and deploy.
4. On GitHub, change the callback of the OAuth app to `https://getdashhub.app/auth/github/callback` as soon as the deploy is live. GitHub sign-in fails between the two.
5. Run `apps/website/scripts/check-domains.sh`.

Pages of the old domain then answer with a 301 to the same path and parameters. The API, pictures, feeds, sign-in callbacks and `/admin` never do. At startup the site also rewrites the addresses of the pictures it keeps. To go back, swap the two variables, deploy, and restore the GitHub callback.

## Roles

- **Member**: likes, comments, submits extensions, edits their own.
- **Moderator**: reviews submissions (messages to the author, internal notes, publish, ask for changes, refuse), hides listings, edits and locks them, pauses downloads, sets a notice on an extension, deletes comments, sees the statistics.
- **Admin**: everything a moderator does, plus managing users (roles, verified badge, suspension, renaming, deletion) and deleting extensions, profiles, themes and widgets.

Every moderation action and every change to an account goes to the activity log at `/admin/activity`. Webhook changes, changelogs and replies to app feedback do not.

Owners listed in `ADMINS` can configure Discord webhooks at `/admin/webhooks`. The **Reviews** webhook posts new submissions, resubmissions, author edits and newly detected version tags while an extension is waiting for review, and widgets whose HTML code is new or changed. Use a private Discord channel for review notifications.

Uploaded pictures are shrunk to WebP (1920 pixels on the longest side, 10 MB at most before and 4 MB after) and sent to Imgur, which keeps their delete key in the `uploads` table. When Imgur isn't set up or refuses a picture, the site saves it in `UPLOAD_DIR` and serves it from `/img/`, and only while the disk has 2 GB free. SVG files are cleaned and stay on the site, 512 KB at most each. An account keeps up to 200 pictures on the site, SVG files included. All of them are deleted when someone removes them from a listing, when the listing or the account is deleted, and when an upload was never attached to a listing after a day.

## Android companion downloads

Attach the public release APK as `DashHub-Companion.apk` to the current stable DashHub release. The download page picks it up with the other release assets (the site reads them again every 5 minutes at most). Debug APKs are not offered. If a release has no APK, the page links to the setup guide and browser instructions.

## Local development

You need Node 24 and pnpm, and a PostgreSQL database. With Docker:

```sh
docker run -d --name dashhub-market-pg -e POSTGRES_PASSWORD=dev -e POSTGRES_DB=market -p 55432:5432 postgres:17-alpine
```

Copy `.env.example` to `.env`, set `DATABASE_URL=postgres://postgres:dev@localhost:55432/market` and `PUBLIC_URL=http://localhost:5173`, then:

```sh
pnpm install
pnpm demo        # builds the live Hub and editor for the landing page into public/demo and public/assets
pnpm dev
```

`SEARCH_TEST_DATABASE_URL` set to an empty database makes `pnpm test` also check what the extension search finds. It fills that database, then empties it.

Other scripts: `pnpm test`, `pnpm typecheck`, `pnpm build`, `pnpm db:generate` (a new migration after a schema change).

## For search engines and AI assistants

The site serves `sitemap.xml`, `robots.txt` (AI crawlers allowed outside the private pages, with Content Signals for search, answers and training), `llms.txt`, `llms-full.txt`, and a Markdown copy of each extension page at `/extensions/<name>/readme.md`. The developer documentation adds its own: `/developers/llms.txt`, `/developers/llms-full.txt`, and each page with `.md` at the end. The public store API is described in `public/openapi.json`, listed at `/.well-known/api-catalog`, and every page names both in its `Link` header. Pages carry canonical links, Open Graph tags and JSON-LD.

### App feedback replies

Every suggestion is saved as a private ticket, then the suggestion webhook announces it. Visit `/admin/feedback` (an owner account from `ADMINS` is required) to read it and reply. The app shows the conversation in **My feedback** under its existing suggestion form, where the person can write back in plain text (`POST /api/v1/feedback/reply`). A ticket closes five days after your last reply, 30 days after their last message, or as soon as you press **Close ticket**. Replying to a closed ticket reopens it. Each side can add 20 messages. Your replies can include free text, up to eight HTTPS links, and two still images (PNG, JPEG or WebP, up to 2 MB each, 12 a ticket). Images are re-encoded as WebP and carried inline as Base64, so no remote image host sees the recipient. The ticket secret is stored only on the installation that sent it, never in Discord or in a browser URL. Tickets and replies expire after 90 days. Apps up to 0.5.0 see your last six replies and can't write back. Apps before 0.4.6 have no inbox: their suggestions are in the admin, but the person never sees your reply. A suggestion that names neither an app version nor a system is refused with a 422, and one that can't be saved gets a 503.
