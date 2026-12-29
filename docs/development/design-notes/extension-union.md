---
title: Design note, extensions across machines
description: The plan that let a page use the extensions of the server and of its linked PCs.
order: 150
---

# Design note, extensions across machines

> **This is a design note, kept for its reasons.** The design has shipped. The attribute it calls `runs` is `scope` in the code, and file names and line numbers are those of the time. For what an extension can do today, read [Write your first extension](../../extensions/first-extension.md). For the rights of each PC, read [Rights between the server and each PC](../../server/rights.md).

Paths are relative to the repo root. Nothing here was run, it is read from the code.

## 0. The design in short

- A widget keeps its type (`steam.friends`). The machine it runs on is the existing `widget.machine` / `page.machine`. No new type namespace.
- Step 1 rule: an extension the server runs itself stays on the server. Every other extension a PC offers is "relayed": its widget JS comes from the server's own copy on disk, its state and data routes come from the PC through the link.
- A PC never sends code. It sends a sanitised description of its extensions, state deltas under its own namespace, and answers GET requests for its own routes.
- New consent on the PC: one right `extensions`. No new server grant.
- Step 2 adds `Plugin.runs = "local" | "network"` (default `"local"`), and on a server starts network extensions only while the deck uses them.

> Since 0.4.4 the game library is the extension `games` (widgets `games.library` and `games.programs`, actions `games.launch` and `games.stop`, routes under `/p/games`). `steam` keeps the friends and `/p/steam/avatar`. Where this note says `steam.launch` or `/p/steam/cover`, read the `games` name. The bundled ids `games`, `steam`, `epic`, `gog`, `xbox`, `heroic` and `lutris` share the folder `plugins/game_launcher` (`paths.FOLDERS`), and a manifest gives that folder's `widget.js`, `widget.css` and texts once, with the first of them shown.

## 1. Current state

**How a server screen draws a widget**

- Manifest: `GET /api/manifest` (web.py:282-294) calls `Host.manifest()` (host.py:281-322). It lists `host.plugins` only. `script`, `style`, `strings` are given only when the plugin is on (host.py:295-297), `widgets` and `presets` when on or admin (293-294).
- On a server, `discover()` skips the bundled `SESSION_ONLY` folders before importing them (host.py:72, builtin/**init**.py:30-33). They have no manifest entry. Their folders still ship in the image (`Dockerfile:25 COPY plugins/ plugins/`), with `widget.js`, `widget.css` and `locales/`.
- Widget JS: `loadPlugins()` (apps/ui/src/core/store.ts:414-438) does `import("/ext/<pid>/widget.js")`. The route (web.py:359-371) needs a loaded, enabled plugin. The module runs in the page's origin with `window.DashHub` (apps/ui/src/core/registry.ts:335-343). The editor and `/api/admin/*` share that origin.
- No registered component: `Tile` shows `hub.extension_turned_off` (apps/ui/src/hub/PageGrid.tsx). This is today's bug for a PC-only widget on a server screen.
- State: SSE `/api/events` (web.py:79-150) sends `host.visible(...)` (host.py:325-341), which redacts through `plugins.get(key.split("_")[0])`. Keys are `<pid>` and `<pid>_<part>` (api.py:199-200). Plugin widgets read the global `state.value.<pid>` (plugins/game_launcher/widget.js:3, plugins/discord/widget.js:47, plugins/media/widget.js:8). Only core widgets use the `data` prop `Tile` passes (PageGrid.tsx, apps/ui/src/widgets/core.tsx:138).
- Data routes: `/p/<pid>/<name>` (web.py:374-388), enabled plugins only. Widgets use it for images too (`/p/steam/cover`, `/p/steam/avatar`, `/p/media/art`).
- `requires` on a page or a widget hides it while the plugin is off (store.ts:206, PageGrid.tsx).

**How `pc-<cid>` reaches the server and its screens**

- One `RemotePC` plugin per PC (link_server.py:117-145, 252-260). The PC sends `catalog` and `levels` in `hello` (link_client.py:382-385, 285-324), cleaned by `clean_catalog` / `clean_levels` (link_server.py:82-114), registered as `pc-<cid>.<do>` (262-313).
- A press goes through `relay()` (link_server.py:518-549): device rule (525), online, PC rights (531), then `{"t":"run"}`. The PC checks again in `handle()` (link_client.py:488-527).
- State: only `permissions.shared_state` (permissions.py:27-28, 67-75: system, six media fields, four volume fields), under the PC right `status`, every 3 s while watched (link_client.py:607-641). Stored at `host.state["pc-<cid>"].state` (link_server.py:221-230, 480-482).
- Field lists: `/api/admin/server/pcs/{cid}/choices` (routes/hosting.py:554), `hub.choices` (link_server.py:551-565), and on the PC a loopback GET with the PC's admin role (link_client.py:543-552).

**Machine binding (b929302)**

- `machine` is validated by `devices.TARGET` (deck.py:82,90, devices.py:20-22). `Host.machine_of` (host.py:450-461) resolves it, `devices.aim` carries it per press (web.py:297-301).
- `Host.aimed` renames to `pc-<cid>.<name>` only for `permissions.MACHINE_PLUGINS` (host.py:463-472, permissions.py:24-25). The same set drives `_Named` (host.py:627), `machine_use` (609-617), and goes to screens as `deck.machine.bound` (web.py:172-178).
- Front: `aimOf`, `scoped`, `reachable` (store.ts:324-377) overlay only system, media, windows, at page level (`show()`, store.ts:379-383). The away overlay "X est hors ligne" exists: `machineStatus` and `tile-away` (PageGrid.tsx), server twin `Aimed.blocked` (host.py:655-662).
- Editor: tile select and page select (`WidgetPanel` and `PagePanel` in apps/ui/src/editor/Inspector.tsx), `machineOptions` (apps/ui/src/editor/machines.ts).

**The mirror**

- Server to PC: `mirror` {deck, enabled, actions, controls} (link_server.py:578-591), the `actions` catalogue (593-617), `readings` deltas every 0.3 s through `_Forward` (148-186, 632-634).
- PC: `Mirror.receive`, `readings`, `owned`, `shows`, `route` (mirror.py:44-86, 165-185). The PC manifest turns a plugin on when `mirror.shows(p)` (host.py:285), only for plugins the PC has loaded, and the JS is the PC's own copy (web.py:364).
- `/p/` on the PC for a server extension: `mirror.fetch` (mirror.py:206-211), `{"t":"fetch"}`, `LinkHub._fetch` (link_server.py:834-862). GET only, mocked request with role view or control, JSON only (857-858). Images never pass.
- Editing: `?deck=server` (store.ts:231,264), `_server_deck` (routes/editor.py:127-134), `mirror.save` renames PC-only actions to `pc-<me>.<do>` (mirror.py:151-161). Extensions dialog, server tab: link kind `plugins` with ops list, enable, config, fetch (link_server.py:785-832, routes/editor.py:239-283, apps/ui/src/editor/extensions/Extensions.tsx).

## 2. Step 1: the union and the relay

**2.1 Identity and collisions**

- Type unchanged. Decks stay valid, `may` lists and CSS keep working.
- Server and a PC both have it: the server wins on the server's pages (as docs/SERVER.md:126 says today). It is not relayed.
- Two PCs have it: `machines` lists both, the tile or page machine select picks one. The select only offers machines that have the extension.
- Resolution, same on the server (`hub.machine_for(pid, target)`) and in the front (`machineFor`): target = `widget.machine || page.machine || auto` (existing). A PC that offers the pid: that PC. The server and it runs the pid: the server. The server does not run it and exactly one PC offers it: that PC (this makes existing decks work with no edit). Otherwise none.
- Limit: plugin JS reads one global `state`, so one page shows one machine per extension. The first tile of that extension on the page decides. The editor aligns the sibling tiles when one changes.

**2.2 Where the union is computed**
On the server, in the hub, merged into `Host.manifest()` (host.py:281). No new endpoint: screens and editors already load one manifest and reload on the `manifest` event (store.ts:535).

- `hub.offers()` returns `{pid: {"meta": Ext, "machines": ["pc:<cid>", ...]}}` for pids the server does not run.
- For each one the manifest gets an entry: `id, name, icon, description, category, builtin: false, enabled: true, relayed: true, machines, widgets, presets, actions: [], controls: [], adds`, plus `script`, `style`, `strings` read from the server's own folder (2.4). Meta comes from the first PC by id that offers it.
- Entries the server runs get `machines: ["server"]`.
- `deck.machine.bound` (web.py:178) becomes `MACHINE_PLUGINS` plus the relayed pids, through one `host.bound()` used at host.py:467, 612, 627 and web.py:178.
- For other PCs: the `mirror` message gains `"offers": {pid: [machines]}`. `Mirror.shows(p)` also accepts a pid in `offers`, so a PC that has the folder loads its own JS. Cache key added at link_client.py:429.

**2.3 What the PC sends**

- `hello` gains `"extensions": [Ext]`. `{"t":"extensions"}` resends it when the PC's manifest changes (hook: `_Listener.put_nowait`, link_client.py:63-71, which already receives every publish).
- `Ext = {id, version, name, icon, description, category, missing, widgets: [{type, label, icon, w, h, fields, needs, keywords, may}], presets: [{label, icon, kind, keywords, widget}]}`. Labels are translated on the PC, like `catalog()` (link_client.py:285). No `settings`, `config`, `secrets_set` or `status` text.
- Only enabled, non builtin extensions, never `permissions.NEVER_PLUGINS`, never a `private_state` plugin. `ADVANCED_PLUGINS` also need the right `advanced`.
- State: the server sends `{"t":"wants","extensions":[pid]}` (pids this PC offers and the server's deck uses, from `usage.types` and `usage.words`). The PC then sends `{"t":"ext_state","data":{key: value|null},"full":bool}` built in `_Listener.put_nowait`, debounced 1 s, full once after each `wants`. Values pass `host.visible(data, "view", False)` first, so `redact()` and `hide_commands()` apply on the PC.
- `Usage.refresh` (usage.py:38-39) counts the server's deck when the right is `status` or `extensions`, and `_share_status` (link_client.py:612-613) keeps the listener for either, so `on_demand` extensions poll while the server watches.
- Routes: `{"t":"ext_get","id","url"}` answered by `{"t":"ext_got","id","status","type","data"|"b64"}`.

**2.4 Widget JS and assets on a server screen**

- `relay.asset_folder(pid, version)`: `PLUGINS/<pid>` for a bundled id (loaded or not), else `USER_PLUGINS/<pid>` when `market.installed_tag` equals the PC's version. Pid must match `market.SLUG` (market.py:14).
- `/ext/<pid>/<file>` (web.py:359-371) also serves that folder when the pid is in `hub.offers()`. Same `EXT_TYPES` filter, same `basename`.
- No folder: `script` is null and `needs_install: "install" | "update"`. The tile says the extension must be installed on the server, the editor links to the server's store.

**2.5 State on the server and in the browser**

- Server keeps each key as `host.state["pc-<cid>_<key>"]`. Never a bare `<pid>` key. Accepted only when `key == pid` or `key.startswith(pid + "_")` for a pid this PC offers.
- Cleared (set to None) when the PC goes offline or stops offering the pid.
- `RemotePC.redact` (link_server.py:142-145) returns the value as is for keys other than its own id. `_Forward` skips echoing a PC its own keys.
- Front: `scoped()` (store.ts:368-377) overlays every `pc-<cid>_*` key of the aimed PC onto its bare name. `show()` (379-383) then applies `machineFor` per relayed extension of the current page. Server twin in `Aimed.__init__` (host.py:641-650) for the Stream Deck.
- Fix the loose filters: `machineOptions` (apps/ui/src/editor/machines.ts) and `machineOf` (apps/ui/src/editor/fields/variables.tsx) must match `^pc-[0-9a-f]{8}$`.
- Editor preview uses the same `Tile` and store, so it needs nothing more. In a PC's editor a tile bound to that PC reads the PC's own state.

**2.6 Data routes**

- New `apps/server/dashhub/hosting/relay.py: call_route(host, app, url, role, commands)`: the body of `_fetch` (link_server.py:838-862) made shared. It returns JSON, or base64 for `image/png|jpeg|webp gif` up to 1.5 MB, and reads a `FileResponse` from disk. No SVG, no HTML, no streams.
- Server: `extension_route` (web.py:374-388), GET, pid offered and not run here: `hub.ext_get(device, pid, path_qs)`. Candidates are the machines the device's deck binds that pid to, online ones, in deck order, first 200 wins. Reply headers: `X-Content-Type-Options: nosniff`, `Content-Security-Policy: sandbox`, `Cache-Control: private, max-age=60`.
- PC: `ext_get` runs `call_route` with role view. The request has no loopback address, so admin-only handlers (plugins/discord/plugin.py:193) refuse.
- Mirror hop: `fetch` carries `device`, and `_fetch` falls through to `ext_get` for an offered pid. Its reply gains `type` and `b64`, so images of server extensions also reach PC screens.

**2.7 Actions**

- `run(w, "steam.launch")` posts `/api/do/<wid>`. `_acting` sets the aim (web.py:297-301). `host.aimed` renames to `pc-<cid>.steam.launch` because the pid is bound, and `relay()` applies device rules and PC rights as today.
- `widget_may` (host.py:591-603): for a relayed widget, allowed when `do` is in the `may` the target PC sent, or shares the widget's pid when it sent none.

**2.8 Offline and other states of a tile**

- PC offline: the JS is still served, `machineStatus` shows `hub.machine_offline` ("MRED est hors ligne"). Offers persist in `clients.json` like the catalogue.
- New kinds in `machineStatus` and `Aimed.blocked`: the PC is online but no longer offers it ("MRED ne partage pas Steam"), no machine resolved ("Choisir un PC"), no copy on the server ("À installer sur le serveur").

**2.9 Rights**

- PC right `extensions` added to `permissions.RIGHTS` and `PRESETS` (permissions.py:7-13). `clean()` leaves it off for PCs already linked. Counted in `summary()` (link_client.py:129-140).
- Server side: the PC needs the grant `show`. No new grant.
- Device rules stay about control: they gate actions in `relay()`. Relayed state follows the screen's role like every other reading, and is already the view-safe version.

**2.10 Compatibility**

- Old decks: unchanged, and the single-offerer rule fixes the existing broken tiles.
- Old PC: sends no `extensions`, so it offers nothing and the server never sends it `wants` or `ext_get`. It ignores `offers`.
- Old server: ignores the new `hello` key and never sends `wants`, so a new PC sends no extension state.

## 3. Step 2: locality and on-demand network extensions

**3.1 Plugin API**
`runs = "local"` in `Plugin` (api.py, next to `on_demand` at :97). `"local"`: needs this machine. `"network"`: only needs the network, a server runs it once for every screen. Default `"local"`, so an installed extension behaves as today.

| network                                                                                                       | reason               | local                                                     | reason                                  |
| ------------------------------------------------------------------------------------------------------------- | -------------------- | --------------------------------------------------------- | --------------------------------------- |
| calendar, rss                                                                                                 | feeds                | activity                                                  | apps                                    |
| elgato, hue, wled, sonos, printers                                                                            | LAN                  | agents                                                    | processes                               |
| github, gitlab, forgejo, jira, linear, todoist, slack, trello, twitch, youtube, jellyfin, plex, kodi, markets, weather | API                  | battery, streamdeck                                       | hardware                                |
| homeassistant                                                                                                 | API                  | clipboard, media, notifications                           | session                                 |
| mail                                                                                                          | IMAP                 | discord, obs, sonar, streamerbot, streamlabs, voicemeeter | app                                     |
| network, websites, gameservers                                                                                | pings                | mcp, spotify, googlehome, kick                            | loopback (sign-in returns to 127.0.0.1) |
| push                                                                                                          | webhooks             | soundboard                                                | audio                                   |
| habits, reminders, notes                                                                                      | data                 | steam                                                     | files                                   |
| docker                                                                                                        | Docker socket or API | simracing                                                 | telemetry of the running game           |
| uptimekuma, adblock, proxmox, grafana, nas, torrents, arr                                                     | LAN                  |                                                           |                                         |
| tailscale                                                                                                     | local API or API     |                                                           |                                         |

**3.2 "Used" on the server**
`host.usage.used` (usage.py:34-62) already is the answer: every plugin id found as a word in the deck JSON, which holds pages, tiles, actions, sequences, automations, profiles, APIs and sounds, plus `IMPLICIT`, `wanted()` and the `reads` closure. Webhooks run deck sequences (routes/push.py:157-170), so they are covered. `push` itself overrides `wanted()` to return True. Add `usage.places(pid)` returning `{tiles, automations, sequences, profiles}` with the same word scan, for the count shown.

**3.3 Start and stop (host.py)**

- `enabled()` (108-111) keeps its meaning: the owner allows it. New `running` set, filled in `_start` (133-146), emptied in `_stop` (157-171).
- On a server, a non builtin `runs == "network"` extension is started only when enabled and used. `Host.start` (117-124) skips the others. `Usage.refresh` ends with `host.sync_running()`: start what became used, stop what is unused once its hold ended (`usage.holds`, 30 s) and no editor is open.
- Wake on demand, with a hold: `Host.run` when the action is missing (528-536), `extension_route` for a dormant plugin (web.py:378, the settings lists need it), `set_config` (236-247).
- `opt_in`: on a server, first use adds a network extension to `opted` unless it is in `disabled`. The switch off writes both sets (`set_enabled`, 223-234), the switch on already does (`enable_on_start`, 208-211). So "off" means blocked, and a blocked extension becomes relayable from a PC (2.1).
- Done as `Host.on_call`: an `always` extension (push, reminders, calendar, homeassistant) is not on call, since it works with no screen. That replaces the `wanted()` override planned for push. The first use does not opt in an extension a PC already serves to the pages.
- `SESSION_ONLY` (builtin/**init**.py:30) stays the list of bundled local extensions a server does not import. A test keeps it inside the bundled `runs == "local"` set. Local extensions outside it (obs, streamdeck, streamerbot, streamlabs, voicemeeter) still run on a server when an admin turns them on.
- PCs: nothing changes. `mirror.owned` (mirror.py:83-86) still lets a PC's own copy win on its screens.

**3.4 Server tab of Extensions**
`_plugins` list (link_server.py:789-809, `PLUGIN_KEYS` :41) and the server's own manifest add `runs`, `running`, `used` (the `places` counts) and `machines`. States: Installed (dormant), Used by N, Needs setup (used and `missing`), Blocked, and for a relayed one "Runs on MRED". Relayed entries are listed read only.

**3.5 Breaking change?**
No. The attribute is additive and its default keeps today's behaviour. `docs/plugin-api-breaks.json` stays empty. Document `runs` in docs/PLUGIN_API.md (table at :22-25) and docs/PLUGINS.md, add it to `plugins/_template/plugin.py`, and set `plugins/_template/dashhub.json` to the release that ships it.

## 4. Security

| Crossing                    | Direction               | Check                                                                                            |
| --------------------------- | ----------------------- | ------------------------------------------------------------------------------------------------ |
| `extensions` (descriptions) | PC to server            | PC right `extensions`, server grant `show`, `clean_extensions`                                   |
| `ext_state`                 | PC to server            | same right, key must belong to an offered pid, stored under `pc-<cid>_` only                     |
| `ext_get` / `ext_got`       | server asks, PC answers | PC: right, pid shared, exact `/p/<pid>/<name>`, GET, role view. Server: type allowlist, size cap |
| `wants`, `offers`           | server to PC            | pid lists only, no secret                                                                        |

- **No JS from a PC, ever.** A screen and the editor share an origin, so pushed JS would be an admin takeover. JS, CSS and strings come from the server's own folder, chosen by a pid that passed `market.SLUG`. A market extension needs the same tag installed on the server.
- **Descriptions are data.** The server uses its own declaration when it has the class loaded. Reserved ids are refused: builtins, `pc-*`, `server`, `vars`, `states`, `clock`. Text is capped (120 chars) and only ever rendered as text (no HTML sink in apps/ui/src or in the bundled widgets). Icons match `ICON` (link_server.py:32). Fields go through `_field` (63-79).
- **Presets could smuggle actions.** Keep a preset only when its widget type is `button`, `slider` or `<pid>.*`, every `do` and `control` in it starts with `<pid>.`, and it holds no `html` or `web` type. `may` entries must start with `<pid>.`.
- **State cannot leave its namespace.** A PC only changes tiles bound to itself. It cannot write the server's keys, `vars`, or another PC's keys.
- **Secrets.** Settings never cross. The PC sends the view-safe state. `agents`, `activity`, `push`, `flow`, `api`, `link` never cross.
- **Limits.** `extensions`: 64 extensions, 40 widgets and 60 presets each, 512 KB. `ext_state`: 256 KB per key, 200 keys and 2 MB per PC, one message per second. `ext_get`: 8 s, 1.5 MB, 4 in flight per PC, 60 per 10 s per device, cache of 64 answers for 60 s. Over a limit: dropped, with a line in `hub.log` (`_note`, link_server.py:359). The socket cap stays 4 MB (link_server.py:407).
- **Residual.** Relayed state feeds trusted widget code. A URL inside it can make a screen load a remote image.

## 5. Implementation plan

Tests run with `apps/server/.venv/Scripts/python.exe apps/server/tests/hosting/test_union.py` (new file, style of apps/server/tests/hosting/test_hosting.py: `SimpleNamespace` hosts, plain asserts, a `main()`), then `apps/server/tests/hosting/test_hosting.py`, `apps/server/tests/extensions/test_usage.py`, and `pnpm --dir web check`. Review by the `security` agent after phase 1 and after phase 3.

**Phase 1, backend of step 1.** Three parts in parallel against the contract in 2.2 to 2.6.

- 1A PC side. Files: `link_client.py`, `permissions.py`, `usage.py`. Goal: right `extensions`, `extensions` message, `wants`, `ext_state`, `ext_get`. Tests: right off sends nothing, never-list, advanced gate, admin-only route refused, state is redacted.
- 1B Hub. Files: `link_server.py`, new `relay.py`, new `test_union.py`. Goal: `clean_extensions`, `offers()`, `machine_for()`, state namespace, `ext_get` with cache and limits, `wants`, `offers` in the mirror, `_fetch` fall-through, `RemotePC.redact`. Tests: reserved ids, preset with a foreign action dropped, key outside the pid dropped, cleared when offline, two PCs, old PC without `extensions`.
- 1C Host and routes. Files: `host.py`, `web.py`, `mirror.py`. Goal: manifest merge, `host.bound()`, `widget_may`, `Aimed` overlay, `/ext` and `/p` relays, `Mirror.offers`. Tests in `test_rights.py` (`test_aim`): manifest union, script from the server's folder, none without a folder, rename of a relayed action.
- Sequential after the three: wire 1B and 1C together, run all server tests.

**Phase 2, front of step 1.** Two parts, in parallel with phase 1.

- 2A Screens. Files: `apps/ui/src/core/store.ts`, `apps/ui/src/hub/PageGrid.tsx`. Goal: `machines` on `PluginInfo`, `machineFor`, overlay in `scoped()` and `show()`, new tile states.
- 2B Editor (designer). Files: `apps/ui/src/editor/library/Library.tsx`, `model.ts`, `Inspector.tsx`, `Fields.tsx`, `Extensions.tsx`, and `LinkPanel.tsx` for the new right (the PC rights list). Goal: "Steam · MRED" on relayed items, machine stamped on drop, select limited to machines that have it, siblings aligned, relayed entries out of the toggle list.
- Sequential last: locale keys in every language (`apps/server/dashhub/locales/*.json`, `apps/ui/src/i18n/*/hub.json`, `editor.json`, `hosting.json`), `docs/SERVER.md`, then a manual check on a local server and PC pair on spare ports. Never port 42829, never 100.85.97.82.

**Phase 3, step 2.** Three parts in parallel, after phases 1 and 2 are merged.

- 3A API. Files: `api.py`, every `plugins/*/plugin.py`, `plugins/_template/*`, `docs/PLUGIN_API.md`, `docs/PLUGINS.md`, plus `wanted()` returning True in `plugins/push/plugin.py`. Check, in `test_union.py`: every bundled plugin has the value of the table, `SESSION_ONLY` is inside the local set.
- 3B Lifecycle. Files: `host.py`, `usage.py`, `web.py`. Tests in `test_usage.py`: dormant at start, started on first use, stopped after the hold, woken by an action and by a route, first use opts in, a blocked one stays off.
- 3C Server tab (designer). Files: `link_server.py` (`_plugins` only), `Extensions.tsx`, `store.ts` types. Check: `test_server_extensions` (test_relayed_extensions.py) extended with the new keys.
- Sequential last: locales, then the security review.

## 6. Open questions

1. **Consent on the PC.** One switch "share this PC's extensions", or a list per extension? Recommendation: one switch, on in the Recommended preset for new links, off for PCs already linked, with clipboard, Home Assistant and Google Home behind `advanced`. A list per extension is safer on a server shared by several people and can come later without a protocol change.
2. **Does using a network extension turn it on?** Recommendation: yes for anyone who may edit the server's pages, unless an admin blocked it. The trade-off: an Editor PC can wake an extension that needs no setup (weather, websites, network). It can never configure one.
3. **Services only reachable from home (Hue, Elgato, printers, Google Home, a local Home Assistant) when the server is a VPS.** Recommendation: keep two values. The admin blocks the extension on the server and it is then relayed from a PC that runs it.
4. **A market extension only a PC has.** The server needs its own copy. Recommendation: the tile and the library say so and link to the server's store. A one-click "install on the server" through the link is a follow-up.
5. **One machine per extension per page.** Recommendation: accept it now. Lifting it means bundled widgets read the `data` prop instead of the global state, one extension at a time.
