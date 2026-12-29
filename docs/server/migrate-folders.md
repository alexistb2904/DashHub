---
title: Move to the new folders
description: Update a source checkout, a systemd server or a fork from the folders of DashHub 0.5.6 to the new ones.
order: 170
---

# Move to the new folders

DashHub 0.5.6 and DashHub Server 0.1.16 are the last versions with the old folders. From the next version on, every program lives in `apps/`, the native engines in `engines/`, the build tools in `tools/` and the hosting files in `deploy/`.

Your settings and your pages do not move, and their format does not change.

## Who needs to do something

**Nothing to do:**

- DashHub installed with an installer, a package, the AppImage or `install.sh`, on Windows, Linux or macOS.
- DashHub Server in Docker with the published image `ghcr.io/alexistb2904/dashhub-server`.
- Extensions, installed or published. The API they import keeps its names.
- The Android apps.

**Something to do, once:**

| You have | Go to |
| --- | --- |
| A server that runs with systemd, without Docker | [Server with systemd](#server-with-systemd) |
| A checkout started with `start.sh` or `start.ps1` | [Source checkout](#source-checkout) |
| An image built from a checkout, or from ours | [Docker image built from a checkout](#docker-image-built-from-a-checkout) |
| Your own copy of the website | [The website](#the-website) |
| A script that downloads files from the repository | [Files downloaded from GitHub](#files-downloaded-from-github) |
| A script that calls `packaging/*.py` or imports from `server/` | [Scripts and extension tests](#scripts-and-extension-tests) |
| A fork or a branch that is not merged yet | [Forks and pending branches](#forks-and-pending-branches) |

## Old and new folders

| Old | New |
| --- | --- |
| `server/` | `apps/server/` |
| `web/` | `apps/ui/` |
| `desktop/` | `apps/desktop/` |
| `companion/` | `apps/android/` |
| `legacy-companion/` | `apps/android-legacy/` |
| `market/` | `apps/website/` |
| `native/clip/` | `engines/clip/` |
| `external-plugins/ocr/` | `engines/ocr/` |
| `packaging/linux/` | `deploy/linux/` |
| `packaging/docker/` | `deploy/docker/` |
| `packaging/msix/`, `packaging/build-msix.ps1` | `deploy/msix/` |
| The other scripts of `packaging/` | `tools/`, see [the list](#scripts-and-extension-tests) |
| `examples/vision-hud/` | `examples/extensions/vision_hud/` |

These did not move: `plugins/`, `data/`, `docs/plugin-api-breaks.json`, the `Dockerfile` and the Compose files at the root, and the scripts `install`, `uninstall` and `start`.

## The migration script

`tools/migrate.py` does the repetitive part. It needs Python 3.11 or newer and nothing else. On Linux and macOS, type `python3` if `python` does not exist. Run it from the checkout, after you got the new version:

```sh
python tools/migrate.py                    # shows what it would do, changes nothing
python tools/migrate.py --apply            # does it
python tools/migrate.py --apply --clean    # also deletes the old build folders
```

1. **Service (Linux).** It replaces the old folders of this checkout in `/etc/systemd/system/dashhub-server.service`, and in what `systemctl edit` added. The other lines stay. The original is kept beside it, with `.bak` at the end. For another unit, add `--unit my-dashhub` or `--unit /path/to/my.service`. It does not run `systemctl`: it prints the command to run.
2. **Local files.** It moves what Git leaves behind and you may need: `market/.env`, and the keystores (`.jks`, `.keystore`) and `local.properties` of the two Android apps. It never replaces a file that exists, and never shows what is inside.
3. **Old build folders.** It lists `server/.venv`, `web/node_modules`, `desktop/src-tauri/target` and the like, with their size. It deletes them with `--apply --clean` only, and keeps any folder in which Git has files.

It then lists what else is in the old folders. The new `.gitignore` hides those folders, so `git status` no longer shows these files. Move or delete them yourself.

It does not touch `data/` or `secrets/`, and does not go through links. You can run it again at any time.

If you use `--unit`, keep it when you add `--clean`. The script then keeps the Python environment the service runs from.

## Server with systemd

The unit you copied to `/etc/systemd/system/` starts in `/opt/dashhub/server`, which no longer exists. The server keeps running until its next restart, then it cannot start. `systemctl status dashhub-server` or `journalctl -u dashhub-server` shows:

```text
dashhub-server.service: Changing to the requested working directory failed: No such file or directory
dashhub-server.service: Main process exited, code=exited, status=200/CHDIR
```

If an old `server/` folder is still there with leftovers in it, the message is this one instead:

```text
No module named dashhub.__main__; 'dashhub' is a package and cannot be directly executed
```

Both mean the same thing: the unit still names the old folder. Your data in `/var/lib/dashhub` is safe.

### With the installer

`install.sh` does the update for you when the checkout is still at 0.1.16 or older. If you already checked out a newer version, do the steps of [By hand](#by-hand) that follow `git checkout`.

Run it as your own account, which must be able to use `sudo`:

```sh
curl -fsSL https://raw.githubusercontent.com/alexistb2904/DashHub/main/install.sh | bash
```

It shows what will change, then asks. After your yes, it checks out the newest `server-v` tag, installs the Python packages, builds the pages, changes the unit and restarts the service. If a step fails, it puts the previous version back. It does not install the desktop app unless you say so.

The update runs as a service of its own, `dashhub-server-update`. It goes on if you press Ctrl+C or if your SSH session closes. To stop it and get the previous version back:

```sh
sudo systemctl stop dashhub-server-update
```

Add `--dry-run` after `bash -s --` to only see the changes. It stops if you changed files the new version replaces. It does nothing if the server does not come from `git clone`, or if the unit is a link: update by hand then.

### By hand

Update like this, once. Replace `<version>` by the version you want:

```sh
cd /opt/dashhub
sudo git fetch --tags
sudo git checkout server-v<version>
sudo .venv/bin/pip install -r apps/server/requirements.txt
(cd apps/ui && sudo corepack pnpm install --frozen-lockfile && sudo corepack pnpm build)
sudo .venv/bin/python tools/migrate.py
sudo .venv/bin/python tools/migrate.py --apply
sudo systemctl daemon-reload
sudo systemctl restart dashhub-server
```

The first `migrate.py` only shows the change, so you can read it. If you never edited the unit, this does the same:

```sh
sudo cp deploy/linux/dashhub-server.service /etc/systemd/system/
```

If you prefer to change it by hand, only one line is different:

```ini
WorkingDirectory=/opt/dashhub/apps/server
```

Later updates need no more than the steps of [Update the server](update.md).

If your unit runs a Python in `/opt/dashhub/server/.venv`, that line stays as it is and still works, because Git leaves the folder in place. To move it too, create `apps/server/.venv`, install the requirements in it, then run the script again.

## Source checkout

```sh
git pull
python tools/migrate.py --apply
```

`start.sh` and `start.ps1` also offer it at the first start after `git pull`.

Then start DashHub as before, with `./start.sh` or `.\start.ps1`. The first start needs the network: it makes a new Python environment in `apps/server/.venv` and installs the packages of `apps/ui`. Your settings stay in `data/`.

After that first start, `python tools/migrate.py --apply --clean` frees the disk space of the old folders. Start DashHub once before: if you connected AI agents to it, their hooks may run from `server/.venv`, and DashHub gives them the new address when it starts.

To take care of by hand:

- **Clips engine (Windows and macOS).** Build it again in `engines/clip` with `cargo build --release`.
- **Your own shortcuts, scheduled tasks or services** that run `python -m dashhub` in `server/`. They must use `apps/server/` and its Python environment.
- **Android keys.** If `DASHHUB_ANDROID_KEYSTORE` names a file in the old folders, change it to the new address.

## Docker image built from a checkout

The root `docker-compose.yaml`, `docker-compose-coolify.yaml` and `Dockerfile` keep their place and their settings. The volume keeps its name, so your data is found again. Update as usual:

```sh
git pull
docker compose up -d --build
```

On Coolify, a server deployed with `/docker-compose-coolify.yaml` needs no change.

If you use the file in `packaging/docker/` of the checkout, change to `deploy/docker/`. The old copy is only there for a while.

If your own `Dockerfile` starts from our image, or if you mount folders into the container, some paths inside the image are different:

| Old | New |
| --- | --- |
| `/app/server` | `/app/apps/server` |
| `/app/web/dist` | `/app/apps/ui/dist` |
| `/app/plugins` | The same |
| `/data` | The same |

`docker compose exec dashhub python -m dashhub --server admin reset` works as before.

## The website

**On Coolify.** Change two fields of the resource before you deploy the new version. Until then the deployment fails, because the Compose file is not at its old place.

- Base directory: `/apps/website`
- Docker Compose location: `/docker-compose.yaml`

Reload the Compose file, check that the domain is still on the `market` service, then deploy. The service name, the variables and the folder of the pictures, `/srv/dashhub-market/uploads`, did not change.

**By hand, with Docker Compose.** Compose names a project after the folder of its file. That folder was `market` and is now `website`. Keep the old name, or Compose starts a second website beside the first:

```sh
python tools/migrate.py --apply
docker compose -p market -f apps/website/docker-compose.yaml up -d --build
```

The script moves `market/.env` to `apps/website/.env`, where Compose looks for it.

## Files downloaded from GitHub

GitHub does not redirect a file that moved. On `main`:

| Old address | What happens |
| --- | --- |
| `packaging/docker/compose.yaml`, `packaging/docker/compose.bridge.yaml` | Still there for a while, as copies. Change to `deploy/docker/` |
| `packaging/install-linux.sh` | Still there for a while. It starts `tools/local-install/install-linux.sh` |
| `packaging/linux/70-dashhub.rules` | Gone. Use `deploy/linux/70-dashhub.rules` |
| Anything else in the old folders | Gone. Use the new folder |
| `install.sh`, `install.ps1`, `uninstall.sh`, `uninstall.ps1` | The same |

An address with a tag, such as `.../DashHub/v0.5.6/packaging/linux/70-dashhub.rules`, works forever.

With `curl`, use `-f`. Without it, `curl` saves the text of the 404 page in your file and says nothing.

## Scripts and extension tests

| Old | New |
| --- | --- |
| `packaging/build.py`, `packaging/licenses.py`, `packaging/dashhub-server.spec` | `tools/bundle/` |
| `packaging/test_all.py`, `packaging/test_bundle.py`, `packaging/test_vision_native.py`, `packaging/verify_vision_bundle.py` | `tools/checks/` |
| `packaging/make-macos-signing-cert.sh` | `tools/release/` |
| `packaging/translations.py` | `tools/translations.py` |
| `packaging/install-linux.sh`, `packaging/build-install-linux.sh`, and the same for Windows | `tools/local-install/` |
| `packaging/docker/smoke.sh` | `deploy/docker/smoke.sh` |
| `server/test_*.py` | `apps/server/tests/<area>/` |

The bundled server is now built in `tools/bundle/out/`, not in `packaging/build/`.

A test that adds `<DashHub>/server` to `sys.path` must use `<DashHub>/apps/server`. To work with both:

```python
import sys
from pathlib import Path

dashhub = Path("../DashHub")
sys.path.insert(0, str(next(p for p in (dashhub / "apps" / "server", dashhub / "server") if p.is_dir())))
```

Inside `dashhub`, the modules are sorted into packages: `dashhub.deck` is now `dashhub.dashboard.deck`, for example. The old names still work. The full list is in [`_old_names.py`](https://github.com/alexistb2904/DashHub/blob/main/apps/server/dashhub/_old_names.py).

## Forks and pending branches

Git follows renamed files, so most changes land in the right place by themselves. Commit your work first. In these commands, `upstream` is the remote of `alexistb2904/DashHub`.

**Rebase**, for a branch with a few commits. Go to the last commit with the old folders first, so that real conflicts do not mix with the moves:

```sh
git fetch upstream
move=$(git log --diff-filter=A --format=%H -1 upstream/main -- apps/server/VERSION)
git rebase "$move^"
git -c merge.directoryRenames=true rebase upstream/main
```

**Merge**, for a fork that lives on:

```sh
git fetch upstream
git -c merge.directoryRenames=true merge upstream/main
```

`merge.directoryRenames=true` also moves the files you added in an old folder. Without it, Git moves them too, but stops and asks you to confirm each one with `git add`.

Then check three things:

- `git ls-files server web desktop companion legacy-companion market native external-plugins` prints nothing. What it prints is still in an old folder: move it with `git mv`.
- A file that was split into several shows a conflict. Put your change by hand in the new file that holds this part.
- A module you added directly in `apps/server/dashhub/` still works. Move it to the package it belongs to when you can.

Do not start a branch again from a copy of your old files: you would undo changes made since.

## Go back

The data is the same for both versions, so you can go back.

```sh
git checkout v0.5.6
```

Use `server-v0.1.16` for a server, and install its requirements and build `web/` again as its own guide says.

- **Service:** copy `/etc/systemd/system/dashhub-server.service.bak` over the unit, then run `sudo systemctl daemon-reload` and restart it.
- **Local files:** move `apps/website/.env` and the Android keys back **before any `git add`**. The old `.gitignore` does not know the new folders, so Git would offer to commit them.
- **Build folders:** `start.sh` and `start.ps1` make them again if you deleted them.
