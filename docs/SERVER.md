# DashHub Server

DashHub Server is the same DashHub, running on a machine that stays on: a Raspberry Pi, a NAS, a home lab box or a small Linux server. It keeps your profiles, serves the dashboards to your screens, drives Cast and runs your automations, even when every PC is off.

It is a mode of the existing server, not a second app. The editor, the profiles, the automations, screen pairing and Cast are the ones you already know. On a PC nothing changes: "This computer" stays the default.

- [Start in 10 minutes (Pi, NAS)](#start-in-10-minutes-pi-nas)
- [VPS and Coolify](#vps-and-coolify)
- [How it works](#how-it-works)
- [Move my pages to the server](#move-my-pages-to-the-server)
- [Reference](#reference)

Releases and tests are described in [SERVER-DEV.md](SERVER-DEV.md). A French quick start is in [SERVER_FR.md](SERVER_FR.md).

## Start in 10 minutes (Pi, NAS)

You need a Linux machine with Docker on your home network. The published image runs on amd64 and arm64, so a Raspberry Pi 4 or 5 works.

1. Get the Compose file of the published image and start it:

   ```sh
   mkdir dashhub && cd dashhub
   curl -O https://raw.githubusercontent.com/alexistb2904/DashHub/main/packaging/docker/compose.yaml
   docker compose up -d
   docker compose logs dashhub
   ```

   Change `TZ: Europe/Paris` in `compose.yaml` first if you live elsewhere. Schedules and automations follow it.

   If `curl` gets a 404 or `docker compose` can't pull the image, no server release is out yet. Use [Build it yourself](#build-it-yourself) below instead, then come back to step 2.

2. The log shows the two addresses and a setup code:

   ```
   DashHub server is running.
     Screens and Cast: http://192.168.1.20:8770/
     Editor:           https://192.168.1.20:8771/edit
     Root certificate (DashHub server CA) fingerprint, SHA-256: 5c9f2e…
     First time: open the editor and enter this setup code: FAM8-2W2N-4QAS
   ```

3. Open the editor address from any device on your network. The browser warns about the certificate the first time, because it comes from the server's own authority. In the certificate details, choose the top certificate of the chain, named "DashHub server CA", and check that its SHA-256 fingerprint matches the one in the log. Then continue. Enter the setup code and choose a password of 10 characters or more. The editor starts in your browser's language.

4. In the editor, Settings, Server shows three first steps. Each one ticks itself once it is done, and the list stays until all three are done or you hide it:
   1. **Link a PC and copy its pages.** See [Move my pages to the server](#move-my-pages-to-the-server).
   2. **Add a screen.** Scan the QR code or open the screens' address on a phone, a tablet or a TV browser, then allow it in Settings, Devices.
   3. **Check the time zone.** The server shows the zone it runs on. Press "It's right" if it is, or change `TZ` in `compose.yaml` and run `docker compose up -d` again.

The file uses host networking, because Cast needs it to find your TVs. If host networking isn't available (Docker Desktop on Windows or macOS, some NAS systems), use `packaging/docker/compose.bridge.yaml` instead and read [Docker networking and Cast](#docker-networking-and-cast).

Data lives in the `dashhub-data` volume (`/data` in the container): settings, profiles, the admin password hash, the certificate authority and the linked PCs. Back up that volume to keep everything.

### Build it yourself

To build the image from the source instead of pulling it, for example to test a branch:

```sh
git clone https://github.com/alexistb2904/DashHub
cd DashHub
docker compose up -d --build
docker compose logs dashhub
```

The root `docker-compose.yaml` builds from the checkout with host networking. Run `docker compose up -d --build` again after pulling changes. The named data volume is kept.

## VPS and Coolify

**On a remote server, your screens at home go through a linked PC.** A VPS cannot see your home network, so it finds no TV to cast to. Behind Docker's bridge network it also sees every device at the same address, so it cannot tell your screens apart. Pair the screens at home to a linked PC on your network and set them to the server's pages: the PC shows them and passes the presses on. The server's editor says so at the top of Settings, Server when it detects this setup.

A VPS that reaches your home network through a VPN such as WireGuard can cast directly. Set `DASHHUB_SECOND_ADDRESS` to its address on that network, for example `192.168.1.200`. The server then publishes both ports on it, gives it to the devices at home and searches that network for TVs.

Use `docker-compose-coolify.yaml`. It builds from source, uses bridge networking and publishes both ports only on the private IPv4 address set in `DASHHUB_ADDRESS` (for example the host's Tailscale address) and on `DASHHUB_SECOND_ADDRESS` if set. In this file, each variable holds one address.

- **Coolify.** Choose Docker Compose, use `/` as the base directory and `/docker-compose-coolify.yaml` as the Compose location, set `DASHHUB_ADDRESS`, and `DASHHUB_SECOND_ADDRESS` if needed, then deploy.
- **Any other remote Docker host.** Set the same variable in `.env` and run `docker compose -f docker-compose-coolify.yaml up -d --build`.

Do not add a public HTTP reverse proxy or a generated domain: the editor and the linked PCs use DashHub's own TLS, and a request that went through a proxy never opens the editor. Clients must reach the private address. Keep both ports private and check the host's firewall and VPN rules.

On such a host, Settings, Devices marks the shared address (for example `10.0.13.1`): allowing it would allow every device that reaches the server, so per-device rights would mean nothing. A screen opened through it is told the same thing. Linked PCs are not affected: they prove who they are with their certificate.

## How it works

### Hosting and showing

These are two separate choices.

- **Where to host.** This computer (DashHub runs while the PC is on) or a DashHub server (it runs day and night).
- **Where to show.** Cast to a TV or a Nest Hub, the Android app on a phone or a tablet, any browser, or a Stream Deck. Each screen is paired either to the server or to a linked PC.

A screen paired to the server stays on day and night. A screen paired to a PC turns off with that PC. Settings, Server and Settings, Linked server say it for each screen ("Stays on", "Turns off with Office PC").

### What runs where

The server runs everything that needs no desktop session: profiles, pages, widgets, Cast, timers, feeds, sound, Home Assistant, the network extension, webhooks, schedules and automations.

What needs Windows, macOS or a signed-in desktop stays on the PC that can do it: media keys, volume, the clipboard, notifications, Discord, Voicemeeter, Steam, sleep, shutdown. Link the PC and its actions appear in the server's library under its name ("Office PC · Shut down"). The server sends the action to the PC and gets the result back.

On the server, a network extension that has no reason to run all the time sleeps until a tile, an automation or a sequence uses it, then starts by itself. Settings, Extensions marks it "asleep" or "starts when used". One an admin turned off stays off ("blocked") and a page using it does not start it. An extension a linked PC shares runs on that PC: install it on the server only for its widgets to show there. It stays off on the server, and its data keeps coming from the PC.

When a linked PC is offline, the editor says so, the action fails at once with "Office PC is offline, so the action did not run. It will not be run later.", and the action history keeps that line. Nothing is queued: a shutdown asked at noon never happens at 6 pm because the PC came back.

### Link a PC

1. In the server's editor, open Settings, Server, then "Link a PC". Choose what this PC may do with the server, then "Create the link" and copy it.
2. On the PC, open DashHub, Settings, Linked server. Choose "DashHub server", paste the link, give the PC a name, choose what the server may do there ("Recommended" is selected) and press "Link this PC".
3. DashHub then asks what the PC's screens show. If the server is empty, they keep the PC's pages and DashHub offers to copy them to the server. If the server already has pages, you choose between keeping the PC's pages and showing the server's.

Both sides have their rights from the first second, and both can change them later. The server's name, shown on every linked PC, can be changed in Settings, Server.

### Screens of a linked PC and the relay

In DashHub on the PC, Settings, Linked server, "Pages on this PC's screens" chooses what its screens show: once for every screen ("By default", which also applies to DashHub's own window on the PC), then for each screen on its own, so a tablet can show the server's pages while the Stream Deck keeps the PC's.

- **The server's pages.** The PC is the relay. A press runs on the server, except what only this PC can do (its media keys, volume, apps, its own extensions), which runs on the PC. Going to a page, notifications on the screens, pauses and the logic of a sequence stay on the screen as usual. The server sends its readings, so the widgets show the server's lights, timers and linked PCs. The PC keeps the server's pages while it is away from it and shows them again at the next start.
- **This PC's pages.** The pages made on the PC, as before linking it. They are kept untouched while the server's pages show, and come back as they were.

The PC's own automations keep running on the PC in both cases. On the PC's pages, an action runs on the PC, unless only the server has it.

A PC only works for its server while someone looks. It shares its readings while a screen of the server or of a linked PC is open, and the server sends its own readings to a PC only while a screen of that PC is open.

### Edit the server's pages from a PC

When the server gives the PC "Edit the server's pages", the editor on the PC shows a switch next to the DashHub name: "This PC" or the server's name. Picking the server opens its pages in the same editor, with a note that says so. Each change is saved on the server and reaches every screen that shows its pages. An action only this PC can run (its volume, its apps) is saved under the PC's name, so the server's screens run it on this PC too.

Every open editor, on the server or on a PC, shows the changes saved elsewhere as soon as it has nothing left to save. When two editors save over each other, the second one is told the pages changed elsewhere and chooses between reloading and keeping its own version.

### Which computer a page acts on

Each screen controls one computer. A PC's own screens control that PC. A screen of the server controls the computer set for it in Settings, Devices ("Controls" column), and without a choice the first linked PC, so linking a second PC moves no screen. Pick the server there for a screen that should act on the server.

Pages follow the screen by default ("The computer the screen controls" under "Acts on" in the page's panel). One page can then drive the office PC from the office tablet and the living room PC from the living room screen. A page can instead be pinned to the server or to one PC ("Always Office PC"), and a tile can be pinned apart from its page in its own panel. A pinned tile shows the computer's name as a badge in the editor's preview. These choices only show once a PC is linked.

- **What follows the computer.** The actions and levels that act on a computer (sound, microphone, media, keyboard and mouse, apps, power, brightness, the system) and the readings a PC shares (system, media, volume). Everything else runs where it always did: page changes, sequences, timers, API requests, and extensions such as Home Assistant.
- **Nothing falls back.** When the computer is offline, does not share its readings, or lacks the action, the tile says so ("Office PC is offline") and a press fails with that message. It never runs on another computer instead. The one exception is a tile that only shows CPU, memory or disks: it shows the server's with a "Server" badge.
- An action saved with a PC's name (`pc-<id>.windows.mute`) always goes to that PC, whatever the page says.

The Stream Deck follows the same rules.

### Profiles across machines

A profile that switches on an app follows the apps of one computer, set under "Follows the apps of" in its editor:

- **The computer the screen controls** (default), as above.
- **A PC** or **the server**: that machine only.
- **Any PC**: every machine in sight. The latest app change wins.

While a profile an app brought up is on screen, the pages that follow the screen act on the computer running that app. When no app chose the profile, they act on the computer the screen controls. When the machine that chose a profile goes offline, the screen keeps the profile for 15 seconds, then goes back to the default profile.

### Automations

Each automation shows where it starts and where each action runs. On a server the trigger always comes from the server. An action of a linked PC shows the PC and whether it is online.

The reference case: at noon, the server turns off the lights through Home Assistant, then asks Office PC to shut down. If Office PC is off at noon, the lights still turn off, the automation's history says Office PC was offline, and the shutdown is not run later. If it is on, it shows a notification and shuts down after its delay unless someone cancels.

Triggers that need a keyboard, a mouse or a screen (keys, clicks, screen reading) are not offered on a server.

## Move my pages to the server

**Pages.** On the linked PC, open Settings, Linked server and press "Send my pages to the server". DashHub copies each profile of the PC with its pages and the sequences they use, the same way a profile import does:

- An action that could act on its own (a command, a keyboard shortcut, an extension the server lacks) is turned off and marked for review. Check it in the server's editor and turn it back on.
- An action only the PC can run (its volume, its apps) is saved under the PC's name, so the server's screens run it on that PC.
- From the first linked PC, the copied pages follow the screen, which controls that PC by default. From another PC, the pages are pinned to it ("Always Living room PC") and its profiles follow its apps, so they keep acting on it from any screen.
- Automations and settings are not copied. Pressing the button again adds another copy.
- On a fresh server, the copy replaces its single empty page, so the screens open on your pages. When the PC's pages are not all in profiles, they arrive in one profile named after the PC ("Pages from Office PC").
- The message after the copy says how many actions wait for review, with a button that opens them.

The button needs the "Edit the server's pages" right. Right after linking, DashHub offers the same copy when the server is empty.

**Screens.** DashHub cannot move a screen from a PC to the server by itself yet. To keep a screen on when the PC is off, pair it to the server:

- **Phone, tablet or browser.** Open the server's screens address on it (or scan the QR code in Settings, Server), then allow it in the server's Settings, Devices.
- **Android app.** Add the server's address in the app.
- **Cast.** Add the TV in the server's Settings, Devices and remove it from the PC. This needs host networking, see [Docker networking and Cast](#docker-networking-and-cast).
- **Stream Deck.** Plug it into the server, see [Stream Deck on the server](#stream-deck-on-the-server).

Then remove the screen from the PC's Devices.

## Reference

### Security

- **The editor is HTTPS only**, behind an admin password. Screens use plain HTTP on the first port and only display. Opening `/edit` over HTTP redirects to the HTTPS login.
- **The first password needs a setup code** printed in the server's log and saved in `data/server/setup-code.txt` until it is used.
- **Administration is allowed from private networks and Tailscale only** (`DASHHUB_ADMIN_FROM=lan`). Loopback is not trusted on its own, and a request that went through an HTTP reverse proxy (it carries `Forwarded`, `X-Forwarded-For` or `X-Real-IP`) never opens the editor, wherever the proxy runs. Only `DASHHUB_ADMIN_FROM=any` lifts this. Behind a proxy, every visitor then shares its address, and so its limit of failed sign-ins.
- **PCs pair explicitly** with a link that holds a single-use code (valid 10 minutes) and the fingerprint of the server's certificate. The PC refuses a server whose certificate doesn't match.
- **Transport is TLS with mutual authentication.** The server has its own small certificate authority. At pairing, it signs a certificate for the PC, and from then on both sides prove who they are with standard TLS client certificates (Python `ssl` and `cryptography`, no custom crypto).
- **Admin, display and control are separate.** Screens get "Display only" or "Display and control". The editor needs an admin session. A linked PC only receives actions it allows.
- **The PC decides.** Each PC keeps its own rights in its own data folder and checks every request. The server only sees a copy and has no way to change it. Removing a PC on the server revokes its certificate, and the PC stops at once.
- **No remote shell.** A server can never send a command line. A PC may approve a few named commands itself ("Backup", "Open the NAS"), and the server can only ask for one of those by name.

### What the server lets each PC do

The server decides what each linked PC may do with it. These rights are chosen in "Link a PC" and stay editable with the "Rights" button of each PC in Settings, Server. Each PC's row shows both directions: "Office PC allows: Recommended (50 actions)" and "Role of Office PC here: Editor".

The "Rights" button offers three roles. Each one is only a set of the rights below:

| Role | Rights it turns on |
| --- | --- |
| Screens only | Show the server's pages, Control from its screens |
| Editor | Same, plus Edit the server's pages and See every device |
| Admin | Every right |

"Details" under the roles shows each right as a switch. A mix that matches no role shows as "Custom". "Link a PC" offers the same roles. It starts on "Editor" for the first PC, which sends its pages to the server, and on "Screens only" for the next ones. The Default column below is the Editor role.

Automations run with no screen, so no device rule stops them. A PC that may edit the server's pages but not control the PCs cannot add or change an automation or a sequence that starts a PC's action.

A PC that may not edit the server's pages gets them without the URL, headers and body of their API requests, as a screen does.

| Right | Default | What it does |
| --- | --- | --- |
| Show the server's pages | on | The screens paired to this PC can show the server's pages. |
| Edit the server's pages | on | The editor on this PC can change the server's pages, as the server's own editor would. |
| Control from its screens | on | A press on a screen of this PC can run the server's actions and those of the other PCs. |
| See every device | on | The PC lists the devices of the server and of the other PCs. |
| Manage the devices | off | The PC can change what the server's own screens may do and which PCs each of them may control. |
| Manage the linked PCs | off | The PC can rename or remove the other PCs and change their rights. Never its own. |

#### Link a PC again

A reinstalled PC, or one whose certificate changed, keeps its place with "Link again" on its row in Settings, Server. On the PC, unlink it if it is still linked, choose "DashHub server" and paste the new link. It comes back under the same id, so the pages aimed at it keep working, and it keeps its rights, its rules and the screens paired with it. Each row also shows the PC's DashHub version and flags a PC older than the server.

A PC always decides which PCs its own screens may control. The server's editor shows those rules read-only ("May control, set by Office PC"), and neither the server nor another PC can change them.

### Rights on each PC

In DashHub on the PC, Settings, Linked server shows three presets with a summary of what they allow:

| Right | Recommended | Refuse everything | Allow everything |
| --- | --- | --- | --- |
| Everyday actions (media, volume, apps, links) | on | off | on |
| Share the status (CPU, memory, volume, song) | on | off | on |
| Share this PC's extensions (their widgets show on the server's pages, their settings stay on the PC) | on | off | on |
| Sleep | on | off | on |
| Keyboard, mouse and clipboard | off | off | on |
| Shut down | off | off | on |
| Restart | off | off | on |
| Approved commands | off | off | on |

Sleep, shutdown, restart and approved commands can each be changed on their own. "Allow everything" asks for confirmation and lists what it allows.

Shutdown and restart are never forced. The PC waits for the delay set on it (60 seconds by default, up to 10 minutes), shows a notification, and can cancel from Settings, Linked server. An automation can also cancel with "Cancel shutdown".

### Devices

Settings, Server on the server and Settings, Linked server on each PC show every screen of the setup, grouped by where it is paired: the server, this PC and the other linked PCs. For each screen the list shows its name, what it may do ("Display only" or "Display and control"), whether it stays on, and which PCs it may control.

- A new screen of the server, a browser or a Cast device, starts as "Display only", because it could reach every linked PC. Choose "Display and control" when you allow it.
- A screen of the server can be renamed there. A screen of a PC is renamed in that PC's Devices tab. A name is proposed from what DashHub knows: the TV's Cast name, the phone's model.
- A phone paired with the Android app and allowed as a browser shows as one screen while it checks in from that address.
- A screen may control every linked PC until a rule says otherwise. Select a PC under a screen to refuse or allow it. A refused press fails at once with "Tablet may not control Office PC." and the server's history shows "Device not allowed".
- On a PC, the list needs the "See every device" right. Changing the server's screens needs "Manage the devices".

### Settings

| Variable | Default | What it does |
| --- | --- | --- |
| `DASHHUB_MODE` | `server` in the image | `server` turns on the server mode. `--server` does the same. |
| `DASHHUB_DATA` | `/data` in the image | Where everything is stored. |
| `DASHHUB_PORT` | `8770` | Port for screens and Cast (HTTP). |
| `DASHHUB_TLS_PORT` | port + 1 | Port for the editor and linked PCs (HTTPS). |
| `DASHHUB_ADDRESS` | detected | The address screens and PCs use. Set it on a bridge network or when the server has several addresses. List several with commas: each device gets the one closest to its own address, and the first is the default. |
| `DASHHUB_HOSTS` | none | Other names that reach the server, comma-separated, such as `dashhub.home.arpa` or a Tailscale name. They go into its certificate and its list of accepted hosts. |
| `DASHHUB_ADMIN_FROM` | `lan` | Where the editor can be opened: `lan` (private networks and Tailscale), `local` (this machine only) or `any`. |
| `DASHHUB_BIND` | `0.0.0.0` | Address the server listens on. |
| `TZ` | `Europe/Paris` in the Compose files, UTC without them | Time zone of schedules and automations. Set it to yours. |

### Docker networking and Cast

Cast needs two things from the network:

1. **Discovery.** Chromecasts and Nest Hubs announce themselves with mDNS (multicast on 224.0.0.251, UDP 5353). A container on Docker's default bridge network doesn't see this multicast traffic, so mDNS finds no TV there.
2. **A reachable address.** The TV opens the dashboard at the server's address. That address must be one the TV can reach, not the container's internal 172.17.x.x address.

With `network_mode: host`, both work with no extra setting. Host networking exposes both ports on the host's interfaces, so keep them private with your firewall.

Without host networking, use `packaging/docker/compose.bridge.yaml`:

- Publish both ports with the same numbers on both sides (`8770:8770` and `8771:8771`).
- Set `DASHHUB_ADDRESS` to the host's address on your network, so screens, PCs and the certificate use it.
- Browsers, phones, the Android app, the editor and linked PCs all work.
- Cast discovery by mDNS doesn't work. The editor also looks for Cast devices at every address in the /24 around `DASHHUB_ADDRESS`, so it still finds the TVs on that network. A macvlan network gives the container its own address on your LAN and brings mDNS back.

On a bridge, a device on your LAN usually keeps its own address as seen by DashHub. Requests sent from the Docker host itself appear to come from the bridge gateway. When every device appears at the gateway, see [VPS and Coolify](#vps-and-coolify).

### Stream Deck on the server

A Stream Deck plugged into the server stays on day and night and works like on a PC once the Stream Deck extension is on. In Docker, pass the USB device and allow the container's user to open it:

```yaml
    devices:
      - /dev/bus/usb:/dev/bus/usb
    group_add:
      - plugdev
```

On the host, install `packaging/linux/70-dashhub.rules` in `/etc/udev/rules.d/` and reload udev.

### MIDI and HDMI-CEC on the server

A MIDI device plugged into the server needs the sound devices of the host, and the group that owns them (usually `audio`):

```yaml
    devices:
      - /dev/snd:/dev/snd
    group_add:
      - audio
```

The HDMI-CEC part of the universal remote needs the `cec-client` program, which the image doesn't include. Use a native install for that one, with the `cec-utils` package. The other devices of the universal remote only need the network.

### Docker containers on the server

The Docker extension can show and restart the host's containers. The server's container needs the Docker socket for that, and mounting it read-only doesn't make Docker read-only. [Apps and devices](INTEGRATIONS.md#dashhub-server-in-docker) shows how to give it access, and how a socket proxy limits it.

### Forgot the password

```sh
docker compose exec dashhub python -m dashhub --server admin reset
```

Without Docker:

```sh
sudo -u dashhub DASHHUB_DATA=/var/lib/dashhub /opt/dashhub/.venv/bin/python -m dashhub --server admin reset
```

The command erases the password and every session and prints a new setup code. The running server takes it at once: open the editor and enter the code. The code stays valid after a restart until it is used. `admin sessions` only signs out every browser.

### Without Docker

From a checkout on a Linux machine with Python 3.11 or newer and Node 22:

```sh
sudo useradd --system --home /var/lib/dashhub dashhub
sudo git clone https://github.com/alexistb2904/DashHub /opt/dashhub
cd /opt/dashhub
sudo python3 -m venv .venv
sudo .venv/bin/pip install -r server/requirements.txt
cd web && sudo corepack pnpm install --frozen-lockfile && sudo corepack pnpm build && cd ..
sudo cp packaging/linux/dashhub-server.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now dashhub-server
journalctl -u dashhub-server -f
```

The service runs as the `dashhub` user with its data in `/var/lib/dashhub`, restarts after a crash and stops cleanly on shutdown.

### Update

The server has its own version, released apart from the desktop apps. Its editor shows it in Settings, Updates ("DashHub Server 0.1.0"), checks for a new one at start and then every day, and shows its notes. It never updates itself: the host does.

With the published image:

```sh
docker compose pull
docker compose up -d
```

Built from the checkout (the root `docker-compose.yaml` or Coolify), check out the new version and build again:

```sh
git fetch --tags
git checkout server-v0.1.10
docker compose up -d --build
```

Without Docker:

```sh
cd /opt/dashhub
sudo git fetch --tags
sudo git checkout server-v0.1.10
sudo .venv/bin/pip install -r server/requirements.txt
cd web && sudo corepack pnpm install --frozen-lockfile && sudo corepack pnpm build && cd ..
sudo systemctl restart dashhub-server
```

The data stays where it is in every case.
