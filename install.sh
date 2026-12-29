#!/usr/bin/env bash
# DashHub installer for Linux and macOS: installs or updates DashHub from its latest GitHub release.
#
#   curl -fsSL https://raw.githubusercontent.com/alexistb2904/DashHub/main/install.sh | bash
#   curl -fsSL https://raw.githubusercontent.com/alexistb2904/DashHub/main/install.sh | bash -s -- --version 0.3.6
#
# Run it as yourself, not with sudo: it asks for sudo itself when a package or the udev rule needs it.
# Running it again updates DashHub or repairs it. Your settings and pages are kept.
# From DashHub 0.5.6 or older, it shows what the update will do and asks before doing it. On Linux it does the same for a
# DashHub Server that systemd runs from a checkout (docs/server/migrate-folders.md).
#
# Options:
#   --yes                    answer every question with its default (unattended)
#   --version <x.y.z>        install this release instead of the latest
#   --format deb|rpm|appimage  Linux: the package to install (default: the one already installed, else
#                            .deb with apt, .rpm with dnf or zypper, the AppImage otherwise or when those fail)
#   --no-start               install only; do not start DashHub
#   --dry-run                download and check everything, show what would happen, change nothing
#   --uninstall [--purge]    remove DashHub; --purge also deletes your settings and pages without asking
#
# DASHHUB_REPO=owner/name installs from another repository's releases (a fork).

dashhub_install() {
  set -euo pipefail

  local repo="${DASHHUB_REPO:-alexistb2904/DashHub}"
  local app_id="com.dashhub.desktop"
  local last_old_version="0.5.6"   # the folders of the repository moved after it
  local yes=0 version="" dry=0 start=1 uninstall=0 purge=0 format=""
  local os="" arch="" tty_ok=0 tmp="" sums="" sums_from="" ver="" base=""
  local c_step="" c_ok="" c_warn="" c_err="" c_off=""
  if [ -t 1 ]; then c_step=$'\033[36m'; c_ok=$'\033[32m'; c_warn=$'\033[33m'; c_err=$'\033[31m'; c_off=$'\033[0m'; fi

  step() { printf '\n%s==> %s%s\n' "$c_step" "$1" "$c_off"; }
  info() { printf '    %s\n' "$1"; }
  ok() { printf '    %sOK  %s%s\n' "$c_ok" "$1" "$c_off"; }
  caution() { printf '    %s!   %s%s\n' "$c_warn" "$1" "$c_off"; }
  die() {
    printf '\n%s%s stopped: %s%s\n' "$c_err" "$([ "$uninstall" = 1 ] && echo Uninstall || echo Install)" "$1" "$c_off" >&2
    printf '%sHelp: https://github.com/%s/blob/main/docs/getting-started/install.md  -  issues: https://github.com/%s/issues%s\n' \
      "$c_err" "$repo" "$repo" "$c_off" >&2
    exit 1
  }
  have() { command -v "$1" >/dev/null 2>&1; }

  usage() {
    cat <<EOF
DashHub installer for Linux and macOS.

  curl -fsSL https://raw.githubusercontent.com/$repo/main/install.sh | bash
  curl -fsSL https://raw.githubusercontent.com/$repo/main/install.sh | bash -s -- [options]

Options:
  --yes                      answer every question with its default (unattended)
  --version <x.y.z>          install this release instead of the latest
  --format deb|rpm|appimage  Linux: the package to install
  --no-start                 install only; do not start DashHub
  --dry-run                  download and check everything, change nothing
  --uninstall [--purge]      remove DashHub; --purge also deletes your settings and pages without asking
EOF
  }

  # Questions go to the terminal even when the script arrives through a pipe (curl ... | bash).
  if (: </dev/tty) 2>/dev/null; then tty_ok=1; fi

  ask() { # ask "question" y|n -> 0 for yes
    local question="$1" default="$2" hint answer
    if [ "$default" = y ]; then hint="[Y/n]"; else hint="[y/N]"; fi
    if [ "$yes" = 1 ] || [ "$tty_ok" = 0 ]; then
      if [ "$default" = y ]; then info "$question $hint -> yes (default)"; return 0; fi
      info "$question $hint -> no (default)"; return 1
    fi
    while :; do
      printf '    %s %s ' "$question" "$hint" >/dev/tty
      IFS= read -r answer </dev/tty || return 1
      case "$answer" in
        "") [ "$default" = y ]; return ;;
        [Yy]|[Yy][Ee][Ss]) return 0 ;;
        [Nn]|[Nn][Oo]) return 1 ;;
      esac
    done
  }

  # ---- downloads and checksums ------------------------------------------------------------------------------------
  download() {
    if have curl; then
      local progress=(-sS)
      if [ -t 2 ]; then progress=(--progress-bar); fi
      curl -fL "${progress[@]}" --proto '=https' --proto-redir '=https' --retry 3 --retry-delay 2 \
        --connect-timeout 20 -A dashhub-install -o "$2" "$1"
    else
      wget -q --https-only --tries=3 -U dashhub-install -O "$2" "$1"
    fi
  }

  download_text() {
    if have curl; then
      curl -fsSL --proto '=https' --proto-redir '=https' --retry 3 --retry-delay 2 --connect-timeout 20 \
        -A dashhub-install -H 'Accept: application/vnd.github+json' "$1"
    else
      wget -q --https-only --tries=3 -U dashhub-install -O - "$1"
    fi
  }

  sha256_of() {
    if have sha256sum; then sha256sum "$1" | cut -d' ' -f1
    else shasum -a 256 "$1" | cut -d' ' -f1; fi
  }

  latest_version() {
    local text="" v=""
    # The site's latest.json is what installed copies read to update themselves, so it names the release they would get.
    # The same file on GitHub would count as a download. The site only knows the official repository.
    local site="https://dashhub.alexistb.com/api/v1/latest.json"
    if [ "$repo" != alexistb2904/DashHub ]; then :
    elif have curl; then text="$(curl -fsSL --proto '=https' --proto-redir '=https' --max-time 15 -A dashhub-install "$site" 2>/dev/null)" || text=""
    else text="$(wget -q --https-only --tries=1 --timeout=15 -U dashhub-install -O - "$site" 2>/dev/null)" || text=""; fi
    v="$(printf '%s\n' "$text" | grep -o '"version"[[:space:]]*:[[:space:]]*"[^"]*"' | head -n1 | sed 's/.*"\([^"]*\)"$/\1/')" || true
    if [ -z "$v" ]; then
      text="$(download_text "https://api.github.com/repos/$repo/releases/latest" 2>/dev/null)" || text=""
      v="$(printf '%s\n' "$text" | grep -o '"tag_name"[[:space:]]*:[[:space:]]*"[^"]*"' | head -n1 | sed 's/.*"\([^"]*\)"$/\1/')" || true
    fi
    # the API allows 60 requests an hour per address; the release page redirects to the newest tag as well
    if [ -z "$v" ] && have curl; then
      v="$(curl -fsSLI --proto '=https' -A dashhub-install -o /dev/null -w '%{url_effective}' \
        "https://github.com/$repo/releases/latest" 2>/dev/null | sed -n 's#.*/tag/##p')" || true
    fi
    printf '%s' "$v"
  }

  # The release's checksums, as "sha256  name" lines in $sums: SHA256SUMS.txt, or for releases published before it
  # existed, the SHA-256 digests GitHub computes for each uploaded file.
  load_sums() {
    sums="$tmp/SHA256SUMS.txt"
    if download_text "$base/SHA256SUMS.txt" >"$sums" 2>/dev/null && grep -Eq '^[0-9a-fA-F]{64}[[:space:]]' "$sums"; then
      sums_from="SHA256SUMS.txt"
      return 0
    fi
    local json
    json="$(download_text "https://api.github.com/repos/$repo/releases/tags/v$ver" 2>/dev/null)" \
      || die "release v$ver was not found in $repo (or GitHub could not be reached). Check the version and the connection."
    printf '%s\n' "$json" | grep -o '"\(digest\|browser_download_url\)"[[:space:]]*:[[:space:]]*"[^"]*"' \
      | awk -F'"' '
          $2 == "digest" { d = $4; next }
          $2 == "browser_download_url" {
            n = $4; sub(/.*\//, "", n)
            if (length(d) == 71 && d ~ /^sha256:[0-9a-f]+$/) print substr(d, 8) "  " n
            d = ""
          }' >"$sums" || true
    if [ ! -s "$sums" ]; then
      die "release v$ver has no checksums (no SHA256SUMS.txt and no GitHub digests), so its files cannot be verified. Download it from https://github.com/$repo/releases instead."
    fi
    sums_from="GitHub's file digests"
  }

  listed() {
    awk -v n="$1" '{ f = $2; sub(/^\*/, "", f); if (f == n) { found = 1; exit } } END { exit !found }' "$sums"
  }

  pick_asset() { # pick_asset exact-name glob -> the exact name if the release has it, else the first match of the glob
    local name
    if listed "$1"; then printf '%s' "$1"; return 0; fi
    while read -r _ name; do
      name="${name#\*}"
      # shellcheck disable=SC2254 # the glob is meant to match
      case "$name" in *.sig) ;; $2) printf '%s' "$name"; return 0 ;; esac
    done <"$sums"
    return 1
  }

  fetch_verified() {
    local name="$1" expected actual
    expected="$(awk -v n="$name" '{ f = $2; sub(/^\*/, "", f); if (f == n) { print tolower($1); exit } }' "$sums")"
    [ -n "$expected" ] || die "$name is not listed in the release checksums, so it cannot be verified."
    info "$name ..."
    download "$base/$name" "$tmp/$name" || die "the download failed: $base/$name"
    actual="$(sha256_of "$tmp/$name" | tr 'A-F' 'a-f')"
    if [ "$actual" != "$expected" ]; then
      rm -f "$tmp/$name"
      die "$name does not match its checksum (expected $expected, got $actual). The download was damaged or changed on the way; nothing was installed. If the release was just updated, try again in a few minutes."
    fi
    ok "$name matches its SHA-256 checksum ($sums_from)"
  }

  find_release() {
    step 'Finding the release'
    local tag
    tag="${version:-$(latest_version)}"
    [ -n "$tag" ] || die "could not find the latest release on GitHub. Check the internet connection, or pass --version 0.3.6."
    ver="${tag#v}"
    [[ $ver =~ ^[0-9]+\.[0-9]+\.[0-9]+(-[0-9A-Za-z.]+)?$ ]] || die "unexpected version '$tag'."
    base="https://github.com/$repo/releases/download/v$ver"
    load_sums
    ok "DashHub $ver"
  }

  # ---- agent hooks and data -----------------------------------------------------------------------------------------
  data_dirs() { # see apps/server/dashhub/core/paths.py
    if [ "$os" = macos ]; then
      printf '%s\n' "$HOME/Library/Application Support/$app_id" "$HOME/Library/Caches/$app_id" \
        "$HOME/Library/WebKit/$app_id" "$HOME/Library/HTTPStorages/$app_id" "$HOME/Library/Logs/$app_id" \
        "$HOME/Library/Saved Application State/$app_id.savedState" "$HOME/Library/Preferences/$app_id.plist"
    else
      printf '%s\n' "${XDG_DATA_HOME:-$HOME/.local/share}/$app_id" "${XDG_CACHE_HOME:-$HOME/.cache}/$app_id" \
        "${XDG_CONFIG_HOME:-$HOME/.config}/$app_id"
    fi
  }

  main_data_dir() { data_dirs | head -n1; }

  hook_files() { # see plugins/agents/install.py
    local f
    for f in "${CLAUDE_CONFIG_DIR:-$HOME/.claude}/settings.json" "${CODEX_HOME:-$HOME/.codex}/hooks.json" \
      "$HOME/.copilot/hooks/dashhub.json" "$HOME/.gemini/settings.json" "$HOME/.cursor/hooks.json" \
      "$HOME/.config/muse/settings.json" "$HOME/.gemini/config/hooks.json" "$HOME/.config/opencode/plugins/dashhub.js" \
      "$HOME/.config/amp/plugins/dashhub.ts" "$HOME/.hermes/plugins/dashhub/__init__.py"; do
      if [ -f "$f" ] && grep -qi dashhub "$f" 2>/dev/null; then printf '%s\n' "$f"; fi
    done
  }

  hooks_note() {
    local files
    files="$(hook_files)"
    [ -n "$files" ] || return 0
    caution 'AI agent hooks that DashHub installed are still in:'
    printf '%s\n' "$files" | while IFS= read -r f; do caution "  ${f/#$HOME/\~}"; done
    caution 'The uninstaller leaves these files alone. To remove the hooks, open DashHub first:'
    caution 'Editor > Extensions > AI agents, then Remove on each agent'"'"'s card. Without DashHub, those agents'
    caution 'report a failing hook until the DashHub entries are removed from the files above.'
    caution 'Deleting your data also deletes the hook scripts these files point to.'
  }

  # ---- sudo ---------------------------------------------------------------------------------------------------------
  sudo_ready=0
  sudo_refused=0
  need_sudo() { # need_sudo "why" [optional] -> dies when sudo cannot be used, or returns 1 for an optional step
    [ "$sudo_ready" = 1 ] && return 0
    local why=""
    if ! have sudo; then why="$1 needs root, and sudo is not available."
    elif [ "$sudo_refused" = 1 ]; then why="$1 needs sudo, which this account could not use."
    elif ! sudo -n true 2>/dev/null; then
      if [ "$tty_ok" = 1 ]; then
        info "$1 uses sudo; you may be asked for your password."
        if ! sudo -v; then sudo_refused=1; why="$1 needs sudo, which this account could not use."; fi
      else why="$1 needs sudo, which asks for a password, and there is no terminal to type it in."; fi
    fi
    if [ -n "$why" ]; then
      [ "${2:-}" = optional ] || die "$why"
      caution "$why Skipped."
      return 1
    fi
    sudo_ready=1
  }

  # ---- Linux --------------------------------------------------------------------------------------------------------
  local appimage_dir appimage bin_link desktop_file icon_file autostart_file
  appimage_dir="${XDG_DATA_HOME:-$HOME/.local/share}/DashHub"
  appimage="$appimage_dir/DashHub.AppImage"
  bin_link="$HOME/.local/bin/dashhub"
  desktop_file="${XDG_DATA_HOME:-$HOME/.local/share}/applications/dashhub.desktop"
  icon_file="${XDG_DATA_HOME:-$HOME/.local/share}/icons/hicolor/128x128/apps/dashhub.png"
  autostart_file="${XDG_CONFIG_HOME:-$HOME/.config}/autostart/DashHub.desktop"
  local source_lib="$HOME/.local/lib/DashHub"   # tools/local-install/install-linux.sh
  local udev_rule="/etc/udev/rules.d/70-dashhub.rules"
  local installed_format="" installed_pkg="" installed_ver="" seen_ver="" installed_appimage="" was_running=0

  linux_detect() {
    local out pid
    if have dpkg-query && out="$(dpkg -S /usr/bin/dashhub 2>/dev/null)"; then
      installed_format=deb; installed_pkg="${out%%:*}"
      installed_ver="$(dpkg-query -W -f='${Version}' "$installed_pkg" 2>/dev/null)" || installed_ver=""
    elif have rpm && out="$(rpm -qf /usr/bin/dashhub --qf '%{NAME}\n' 2>/dev/null)" && [ -n "$out" ]; then
      installed_format=rpm; installed_pkg="$(printf '%s\n' "$out" | head -n1)"
      installed_ver="$(rpm -q --qf '%{VERSION}\n' "$installed_pkg" 2>/dev/null | head -n1)" || installed_ver=""
    fi
    if [ -f "$appimage" ]; then installed_appimage="$appimage"
    else
      # an AppImage started from elsewhere (Downloads, ~/Applications): its runtime sets APPIMAGE for the app
      for pid in $(pgrep -u "$(id -u)" -x dashhub 2>/dev/null || true); do
        out="$(tr '\0' '\n' <"/proc/$pid/environ" 2>/dev/null | sed -n 's/^APPIMAGE=//p' | head -n1)" || out=""
        if [ -n "$out" ] && [ -f "$out" ]; then installed_appimage="$out"; break; fi
      done
    fi
    if [ -z "$installed_format" ] && [ -n "$installed_appimage" ]; then installed_format=appimage; fi
    if [ "$installed_format" = appimage ] || { [ -z "$installed_format" ] && [ -d "$source_lib" ]; }; then seen_ver="$(seen_version)"; fi
  }

  linux_pm() { # the distribution's own package manager: Fedora and Arch can have apt installed next to theirs
    local id ids p
    if [ -e /run/ostree-booted ]; then return 0; fi   # Silverblue, Bazzite: packages cannot be installed in place
    # shellcheck disable=SC1091
    ids="$(. /etc/os-release 2>/dev/null && printf '%s %s' "${ID:-}" "${ID_LIKE:-}")" || ids=""
    for id in $ids; do
      case "$id" in
        steamos|nixos) return 0 ;;
        debian|ubuntu) p=apt-get ;;
        fedora|rhel|centos) p=dnf ;;
        suse|opensuse*) p=zypper ;;
        arch) p=pacman ;;
        *) continue ;;
      esac
      if have "$p"; then printf '%s' "$p"; return; fi
    done
    for p in apt-get dnf zypper pacman; do
      if have "$p"; then printf '%s' "$p"; return; fi
    done
  }

  stop_app_linux() {
    local i=0
    pgrep -u "$(id -u)" -x dashhub >/dev/null 2>&1 || { pkill -u "$(id -u)" -x dashhub-server 2>/dev/null || true; return 0; }
    was_running=1
    info 'Closing the running DashHub ...'
    pkill -u "$(id -u)" -x dashhub 2>/dev/null || true
    while pgrep -u "$(id -u)" -x dashhub >/dev/null 2>&1 && [ "$i" -lt 40 ]; do sleep 0.25; i=$((i + 1)); done
    pkill -9 -u "$(id -u)" -x dashhub 2>/dev/null || true
    sleep 1
    pkill -u "$(id -u)" -x dashhub-server 2>/dev/null || true
  }

  has_lib() {
    local libs
    libs="$({ ldconfig -p || /sbin/ldconfig -p; } 2>/dev/null)" || true
    case "$libs" in *"$1"*) return 0 ;; esac
    ls /usr/lib/"$1"* /usr/lib64/"$1"* /usr/lib/*-linux-gnu/"$1"* /lib/*-linux-gnu/"$1"* >/dev/null 2>&1
  }

  pkg_install() {
    case "$1" in
      apt-get)
        quietly sudo env DEBIAN_FRONTEND=noninteractive apt-get install -y -q "$2" </dev/null && return 0
        sudo apt-get update -q </dev/null >/dev/null 2>&1 || true
        quietly sudo env DEBIAN_FRONTEND=noninteractive apt-get install -y -q "$2" </dev/null ;;
      dnf) quietly sudo dnf install -y -q "$2" </dev/null ;;
      zypper) quietly sudo zypper --non-interactive --quiet install "$2" </dev/null ;;
      pacman) quietly sudo pacman -S --needed --noconfirm "$2" </dev/null ;;
      brew) quietly brew install "$2" </dev/null ;;
      *) return 1 ;;
    esac
  }

  check_fuse() { # the AppImage carries its own libfuse, but mounts itself with the system's fusermount
    local pm="$1"
    if [ -e /dev/fuse ] && { [ ! -r /dev/fuse ] || [ ! -w /dev/fuse ]; }; then
      caution 'This account cannot open /dev/fuse (common in containers), so the AppImage cannot mount itself.'
      caution 'Start it with APPIMAGE_EXTRACT_AND_RUN=1 dashhub, or use --format deb or --format rpm.'
    fi
    if have fusermount3 || have fusermount; then ok 'FUSE is installed (the AppImage needs it)'; return 0; fi
    caution 'The AppImage needs FUSE (the fusermount3 command), which is not installed.'
    if [ "$dry" = 1 ]; then info "Would offer to install fuse3."; return 0; fi
    if [ -n "$pm" ] && ask 'Install fuse3 now?' y && need_sudo 'Installing fuse3' optional; then
      if pkg_install "$pm" fuse3 && have fusermount3; then ok 'fuse3 installed'; return 0; fi
      caution 'fuse3 could not be installed.'
    fi
    caution 'Install fuse3 with your package manager. Until then, start DashHub with APPIMAGE_EXTRACT_AND_RUN=1 dashhub'
  }

  egl_package() {
    case "$1" in
      apt-get) printf libegl1 ;;
      dnf) printf libglvnd-egl ;;
      zypper) printf libglvnd ;;
      pacman) printf libglvnd ;;
    esac
  }

  check_egl() { # like every AppImage, it takes libEGL from the system's graphics drivers
    local pm="$1" pkg
    if has_lib libEGL.so.1; then return 0; fi
    pkg="$(egl_package "$pm")"
    caution 'The AppImage needs libEGL (part of the graphics drivers), which is not installed.'
    if [ "$dry" = 1 ]; then info "Would offer to install ${pkg:-it}."; return 0; fi
    if [ -n "$pkg" ] && ask "Install $pkg now?" y && need_sudo "Installing $pkg" optional; then
      if pkg_install "$pm" "$pkg" && has_lib libEGL.so.1; then ok "$pkg installed"; return 0; fi
      caution "$pkg could not be installed."
    fi
    caution 'Install libEGL with your package manager (Debian/Ubuntu: libegl1, Fedora: libglvnd-egl,'
    caution 'Arch and openSUSE: libglvnd).'
  }

  download_source() { # download_source path older-path, from the tag being installed: releases up to 0.5.6 have the older one
    download_text "https://raw.githubusercontent.com/$repo/v$ver/$1" 2>/dev/null || download_text "https://raw.githubusercontent.com/$repo/v$ver/$2" 2>/dev/null
  }

  offer_udev() { # the AppImage cannot install the rule the .deb and .rpm ship (see docs/getting-started/linux.md)
    local d rule="$tmp/70-dashhub.rules" older=
    for d in /etc/udev/rules.d /usr/lib/udev/rules.d /lib/udev/rules.d; do
      [ -f "$d/70-dashhub.rules" ] || continue
      if grep -q '^SUBSYSTEM=="usb"' "$d/70-dashhub.rules"; then ok "udev rule already installed ($d/70-dashhub.rules)"; return 0; fi
      older="$d/70-dashhub.rules"
      break
    done
    have udevadm || { info 'No udevadm here, so the udev rule is skipped.'; return 0; }
    step 'Keyboard, mouse and headset permissions (udev rule)'
    info 'DashHub presses keys and moves the mouse through /dev/uinput, reads SteelSeries headsets over hidraw, and drives the Elgato Stream Deck over USB.'
    info 'A udev rule gives these devices to the user at the computer, as Steam'"'"'s rules do for controllers.'
    if ! download_source deploy/linux/70-dashhub.rules packaging/linux/70-dashhub.rules >"$rule" || ! grep -q 'uinput' "$rule"; then
      caution 'The rule could not be downloaded. See docs/getting-started/linux.md, "One-time step for the AppImage".'
      return 0
    fi
    if [ -n "$older" ]; then
      if cmp -s "$older" "$rule"; then ok "udev rule already installed ($older)"; return 0; fi
      info "The rule already installed ($older) lacks the line for the Elgato Stream Deck."
    fi
    grep -v '^#' "$rule" | sed '/^$/d' | while IFS= read -r line; do info "  $line"; done
    if [ "$dry" = 1 ]; then info "Would offer to install it as $udev_rule."; return 0; fi
    if ask "Install it in $udev_rule (sudo)?" y; then
      if need_sudo 'Installing the udev rule' optional && sudo install -m 644 "$rule" "$udev_rule" </dev/null; then
        sudo udevadm control --reload-rules </dev/null || true
        sudo udevadm trigger --subsystem-match=hidraw --subsystem-match=misc --subsystem-match=usb </dev/null || true
        ok "udev rule installed: $udev_rule"
      else
        caution 'The udev rule could not be installed.'
      fi
    else
      info 'Skipped. If the Keyboard and Mouse actions do not work later, see docs/getting-started/linux.md.'
    fi
  }

  # ---- optional tools -------------------------------------------------------------------------------------------------
  need_tool() { # need_tool "commands, any one is enough" "what it is for" debian fedora-and-opensuse arch
    local c pkg
    for c in $1; do if have "$c"; then return 0; fi; done
    case "$pm" in apt-get) pkg="$3" ;; dnf|zypper) pkg="$4" ;; pacman) pkg="$5" ;; *) pkg="${1%% *}" ;; esac
    info "$pkg: $2"
    packages="$packages $pkg"
  }

  install_tools() { # install_tools package... -> one at a time, so a name this distribution lacks does not block the others
    local p
    for p in "$@"; do
      if pkg_install "$pm" "$p"; then ok "$p installed"; else caution "$p could not be installed."; fi
    done
  }

  offer_extra() { # offer_extra package "what it is for"
    if [ "$dry" = 1 ]; then info "Would offer to install the optional $1 ($2)."; return 0; fi
    ask "Install the optional $1 ($2)?" n || return 0
    if [ "$pm" = brew ] || need_sudo "Installing $1" optional; then install_tools "$1"; fi
  }

  offer_tools_linux() { # the list the setup assistant checks (apps/server/dashhub/platform/linux/deps.py), then what only some features use
    local pm="$1" packages="" wayland=0 kde=0 ffmpeg=ffmpeg
    if [ -n "${WAYLAND_DISPLAY:-}" ] || [ "${XDG_SESSION_TYPE:-}" = wayland ]; then wayland=1; fi
    case "${XDG_CURRENT_DESKTOP:-}" in *KDE*) kde=1 ;; esac
    step 'Tools DashHub uses'
    need_tool pactl 'PC volume and mute' pulseaudio-utils pulseaudio-utils libpulse
    if [ "$wayland" = 1 ]; then need_tool wl-copy 'clipboard' wl-clipboard wl-clipboard wl-clipboard
    elif [ -n "${DISPLAY:-}" ]; then
      need_tool xclip 'clipboard' xclip xclip xclip
      need_tool 'xprop xdotool' 'profiles that follow the app in front' x11-utils xprop xorg-xprop
      need_tool 'xrandr kscreen-doctor' 'moving the mouse to a spot on the screen' x11-xserver-utils xrandr xorg-xrandr
    fi
    need_tool xdg-open 'opening links and files' xdg-utils xdg-utils xdg-utils
    if [ "$kde" = 1 ]; then need_tool 'kdialog zenity' 'the file picker' kdialog kdialog kdialog
    else need_tool 'zenity kdialog' 'the file picker' zenity zenity zenity; fi
    need_tool ping 'the network monitor' iputils-ping iputils iputils
    if [ -z "$packages" ]; then ok 'All installed'
    elif [ -z "$pm" ]; then caution 'Install the ones above the way your distribution does it, if you use these features.'
    elif [ "$dry" = 1 ]; then info "Would offer to install:$packages."
    elif ask 'Install them now?' y; then
      # shellcheck disable=SC2086 # one argument per package
      if need_sudo 'Installing them' optional; then install_tools $packages; fi
    fi

    [ -n "$pm" ] || return 0
    if [ "$pm" = dnf ]; then ffmpeg="ffmpeg-free"; fi
    if ! have ffmpeg; then offer_extra "$ffmpeg" 'plays videos in the video widget, and the radio on this PC'; fi
    if ! have brightnessctl && [ -n "$(ls /sys/class/backlight 2>/dev/null)" ]; then
      offer_extra brightnessctl 'brightness of this laptop screen'
    fi
    if ! have ddcutil; then offer_extra ddcutil 'brightness and inputs of external monitors'; fi
  }

  offer_tools_macos() {
    local pm=brew
    if ! have brew; then return 0; fi
    step 'Optional tools (Homebrew)'
    if ! have ffmpeg; then offer_extra ffmpeg 'plays videos in the video widget'; fi
    if [ "$arch" = x64 ] && ! have brightness; then offer_extra brightness 'brightness of external monitors'; fi
    # since macOS 15.4 only the helper DashHub ships can read what other apps play
    if [ "$(printf '15.4\n%s\n' "$(sw_vers -productVersion)" | sort -t. -k1,1n -k2,2n | head -n1)" = 15.4 ]; then
      info 'To show what any app plays, turn on "Read Now Playing from every app" in the Now Playing extension: no tool needed.'
    elif ! have nowplaying-cli; then offer_extra nowplaying-cli 'shows what any app plays, not only Music and Spotify'; fi
  }

  quietly() {
    if "$@" >"$tmp/command.log" 2>&1; then return 0; fi
    tail -n 25 "$tmp/command.log" | while IFS= read -r line; do info "  $line"; done
    return 1
  }

  apt_install_file() {
    quietly sudo env DEBIAN_FRONTEND=noninteractive apt-get install -y -q --reinstall --allow-downgrades "$1" </dev/null
  }

  version_lt() { # version_lt a b -> 0 when a is older than b
    [ "$1" != "$2" ] && [ "$(printf '%s\n%s\n' "$1" "$2" | sort -t. -k1,1n -k2,2n -k3,3n | head -n1)" = "$1" ]
  }

  is_old() { # is_old version -> 0 for a version with the old folders; unknown is not old
    [[ ${1%%-*} =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]] && ! version_lt "$last_old_version" "${1%%-*}"
  }

  seen_version() { # the last version whose notes were read: the only hint for the AppImage and the copy built from source
    grep -o '"seen_version"[[:space:]]*:[[:space:]]*"[^"]*"' "$(main_data_dir)/settings.json" 2>/dev/null \
      | head -n1 | sed 's/.*"\([^"]*\)"$/\1/' || true
  }

  remove_source_install() { # what tools/local-install/install-linux.sh put in ~/.local
    [ -d "$source_lib" ] || return 0
    rm -rf "$source_lib"
    if [ -f "$bin_link" ] && [ ! -L "$bin_link" ]; then rm -f "$bin_link"; fi
    rm -f "$HOME/.local/share/icons/hicolor/scalable/apps/dashhub.svg"
    info "Removed the copy built from source ($source_lib)."
  }

  write_desktop_entry() {
    local exec_path="$1"
    mkdir -p "$(dirname "$desktop_file")" "$(dirname "$icon_file")"
    if ! download_source apps/desktop/src-tauri/icons/128x128.png desktop/src-tauri/icons/128x128.png >"$tmp/dashhub.png" || [ ! -s "$tmp/dashhub.png" ]; then
      caution 'The icon could not be downloaded; the menu entry uses a generic one.'
    else
      install -m 644 "$tmp/dashhub.png" "$icon_file"
    fi
    # Exec values with spaces are quoted, and \ " ` $ escaped, as the Desktop Entry specification asks
    exec_path="$(printf '%s' "$exec_path" | sed -e 's/[\\"`$]/\\&/g')"
    cat >"$desktop_file" <<EOF
[Desktop Entry]
Type=Application
Name=DashHub
Comment=A touch control deck for your PC, on a Nest Hub or in any browser
Comment[fr]=Un Stream Deck tactile pour le PC, sur un Nest Hub ou dans un navigateur
Exec="$exec_path"
Icon=dashhub
Terminal=false
Categories=Utility;
StartupWMClass=dashhub
EOF
    have update-desktop-database && update-desktop-database -q "$(dirname "$desktop_file")" 2>/dev/null || true
    have gtk-update-icon-cache && gtk-update-icon-cache -q -t -f "${XDG_DATA_HOME:-$HOME/.local/share}/icons/hicolor" 2>/dev/null || true
    ok "Menu entry: $desktop_file"
  }

  # ---- DashHub Server, run by systemd from a checkout -----------------------------------------------------------------
  local server_unit=dashhub-server.service server_found=0 server_root="" server_file="" server_python="" server_uid=""
  local server_tag="" server_before="" server_active=0 server_update=dashhub-server-update.service owner_path="$PATH"
  local server_guide="https://github.com/$repo/blob/main/docs/server/migrate-folders.md#server-with-systemd"

  as_owner() { # as the owner of the checkout, from / because that account may not be able to read the current folder
    local run=(env "PATH=$owner_path" GIT_TERMINAL_PROMPT=0 COREPACK_ENABLE_DOWNLOAD_PROMPT=0 CI=true)
    if [ "$server_uid" != "$(id -u)" ]; then run=(sudo -H -u "#$server_uid" "${run[@]}"); fi
    # the account of the service reads these files too, whatever the umask of the person who runs this
    (umask 022 && cd / && "${run[@]}" "$@" </dev/null)
  }

  server_git() { as_owner git -C "$server_root" "$@"; }

  server_property() { systemctl show -p "$1" "${2:-$server_unit}" 2>/dev/null | sed -n "s/^$1=//p"; }

  detect_server() { # sets $server_root when the server still runs from the old folders of a git checkout
    local folder root
    have systemctl || return 0
    case "$(server_property ActiveState "$server_update")" in
      ""|inactive|failed) ;;
      *) die "DashHub Server is being updated right now. Run this again once it is done. To see it: systemctl status $server_update" ;;
    esac
    folder="$(server_property WorkingDirectory)" || folder=""
    [ -n "$folder" ] || return 0
    server_found=1
    case "$folder" in */apps/server) return 0 ;; */server) ;; *) return 0 ;; esac
    root="${folder%/server}"
    if [ -e "$root/.git" ] && [ -f "$root/apps/server/dashhub/__main__.py" ]; then
      caution "The new version of DashHub Server is checked out in $root. Its service still names the old folder, $folder, which works."
      caution "To finish the move, follow the steps that come after git checkout: ${server_guide%#*}#by-hand"
    elif [ -e "$root/.git" ] && [ -f "$folder/dashhub/__main__.py" ]; then server_root="$root"
    else caution "DashHub Server runs from $folder, which is not a complete git checkout, so this installer cannot update it. See $server_guide"; fi
  }

  preview_server() { # sets $server_tag when the server can be updated, and says why when it cannot
    local tags tag preview
    step 'Checking DashHub Server'
    info "It runs from $server_root, with the folders of DashHub Server 0.1.16 and older."
    need_sudo 'Updating DashHub Server' optional || return 0
    server_uid="$(stat -Lc %u "$server_root/.git")"
    server_file="$(server_property FragmentPath)"
    server_python="$(server_property ExecStart | sed -n 's/^{ path=\(.*\) ; argv\[\]=.*/\1/p')"
    # a server that crashes and is started again by systemd is "activating": it is not stopped
    case "$(server_property ActiveState)" in inactive|failed) ;; *) server_active=1 ;; esac
    mkdir "$tmp/server"
    mkdir -m 700 "$tmp/server/units"
    if [ -L "$server_file" ] || [[ $server_file == "$server_root"/* ]] || [[ ${server_python##*/} != python* ]] || ! cp -R "$server_file"* "$tmp/server/units/"; then
      caution "Its unit is not the documented one, so it has to be updated by hand: $server_guide"
      return 0
    fi
    if ! as_owner corepack --version >/dev/null 2>&1; then
      caution "Its pages are built with Node 22 and corepack, which were not found, so the server stays as it is."
      return 0
    fi
    if ! quietly server_git fetch --tags; then caution 'Its new versions could not be fetched, so the server stays as it is.'; return 0; fi
    tags="$(server_git tag -l 'server-v*' --sort=-v:refname | grep -E '^server-v[0-9]+\.[0-9]+\.[0-9]+$')" || tags=""
    tag="${tags%%$'\n'*}"
    if [ -z "$tag" ] || ! server_git cat-file -e "$tag:apps/server/dashhub" 2>/dev/null; then
      info "No release of the server has the new folders yet${tag:+ (the newest is $tag)}, so it stays as it is."
      return 0
    fi
    server_git update-index -q --refresh >/dev/null 2>&1 || true
    quietly server_git read-tree -m -u -n HEAD "$tag" \
      || die "$tag would overwrite the files above, which were changed in $server_root. Put your changes elsewhere, or undo them with git, then run this again. Nothing was changed."
    server_before="$(server_git symbolic-ref -q --short HEAD || server_git rev-parse HEAD)"

    chmod 755 "$tmp" "$tmp/server"
    preview=""
    if ! server_git show "$tag:tools/migrate.py" >"$tmp/server/migrate.py" || ! chmod 644 "$tmp/server/migrate.py" \
      || ! preview="$(as_owner "$server_python" "$tmp/server/migrate.py" --root "$server_root" --unit "$server_file" --to "$tag" 2>&1)"; then
      info "$preview"
      caution "The change could not be worked out, so the server stays as it is. By hand: $server_guide"
      return 0
    fi
    info "Would check out $tag in $server_root, now at $(server_git describe --tags --always --match 'server-v*')."
    info 'Would install its Python packages and build its pages.'
    printf '%s\n' "$preview" | while IFS= read -r line; do info "  $line"; done
    if [ "$server_active" = 1 ]; then info 'Would restart the service. Its data stays. If a step fails, the version it has now is put back.'; fi
    server_tag="$tag"
  }

  # From here to run_server_update, everything runs as root in a service of its own: see migrate_server.
  put_units() { # put_units folder -> a plain cp keeps the owner and the mode of the file it writes over
    local file target
    target="$(dirname "$server_file")"
    while IFS= read -r file; do
      cmp -s "$1/$file" "$target/$file" || cp "$1/$file" "$target/$file" || return 1
    done < <(cd "$1" && find . -type f)
  }

  restart_server() {
    local pid
    systemctl daemon-reload || return 1
    if [ "$server_active" = 0 ]; then info 'The service was stopped: it stays stopped.'; return 0; fi
    systemctl restart "$server_unit" || return 1
    # systemd starts a server that crashes again and again, active each time: only the same process proves that it runs
    pid="$(server_property MainPID)"
    sleep 15
    if systemctl is-active --quiet "$server_unit" && [ "$pid" = "$(server_property MainPID)" ]; then return 0; fi
    journalctl -u "$server_unit" -n 15 --no-pager 2>/dev/null | while IFS= read -r line; do info "  $line"; done
    return 1
  }

  install_server_packages() { quietly as_owner "$server_python" -m pip install --disable-pip-version-check -r "$server_root/$1/requirements.txt"; }

  update_server() {
    info "Checking out $server_tag ..."
    quietly server_git checkout -q --detach "$server_tag" || return 1
    info 'Installing its Python packages ...'
    install_server_packages apps/server || return 1
    info 'Building its pages, which can take a few minutes ...'
    # shellcheck disable=SC2016 # $1 is for the inner shell
    quietly as_owner sh -c 'cd "$1" && corepack pnpm install --frozen-lockfile && corepack pnpm build' sh "$server_root/apps/ui" || return 1
    info 'Changing the unit and restarting the service ...'
    # on a copy and as the person who runs the installer, so that root runs no code of the checkout
    server_uid="$user_uid" quietly as_owner "$(command -v python3 || printf '%s' "$server_python")" "$tmp/migrate.py" --root "$server_root" \
      --unit "$tmp/units/${server_file##*/}" --only service --apply || return 1
    put_units "$tmp/units" || return 1
    restart_server
  }

  restore_checkout() {
    # A checkout that stopped half way leaves HEAD at the old commit, or at the new one with old files, so git checkout
    # finds nothing to do or refuses: HEAD is moved alone, then the files that differ between the two versions are put
    # back one by one. preview_server checked that none of them had local changes. What the new version added goes
    # first: after an update that filled the disk, git has no room to write even HEAD.
    # shellcheck disable=SC2016 # the $ are for the inner shell
    as_owner sh -c '
      cd "$1" && git diff -z --name-only --no-renames --diff-filter=A "$2" "$3" | xargs -0 rm -f -- || exit
      if git show-ref -q --verify "refs/heads/$2"; then git symbolic-ref HEAD "refs/heads/$2"
      else git update-ref --no-deref HEAD "$2"; fi && git reset -q || exit
      git diff -z --name-only --no-renames --diff-filter=a "$2" "$3" | xargs -0 -r git checkout -q "$2" --
    ' sh "$server_root" "$server_before" "$server_tag"
  }

  restore_server() {
    as_owner rm -rf "$server_root/apps/ui/node_modules" "$server_root/apps/ui/dist" || true
    put_units "$tmp/units.before" || return 1
    # twice: systemctl stop reaches git too, which then stops half way
    quietly restore_checkout || quietly restore_checkout || return 1
    install_server_packages server || caution 'Its Python packages could not be put back.'
    restart_server
  }

  undo_server_update() {
    trap '' TERM
    exec >>"$tmp/update.log" 2>&1   # the trap can run while the output still goes to the log of the stopped command
    caution 'That failed. Putting the previous version back ...'
    if restore_server; then caution 'DashHub Server was not updated. Its previous version is back.'
    else
      caution "DashHub Server was not updated, and its previous version does not run. In $server_root, run"
      caution "git checkout -f $server_before (it drops the changes made to the files of DashHub), then"
      caution "sudo systemctl daemon-reload && sudo systemctl restart $server_unit. See $server_guide"
    fi
    exit 1
  }

  run_server_update() {
    # systemctl stop, or the computer that shuts down
    trap undo_server_update TERM
    update_server || undo_server_update
    trap - TERM
    quietly as_owner "$server_python" "$tmp/migrate.py" --root "$server_root" --only files --apply \
      || caution "The local files of the old folders were not moved. See $server_guide"
    ok "DashHub Server is at $server_tag"
    touch "$tmp/updated"
  }

  migrate_server() {
    step "Updating DashHub Server to $server_tag"
    local work pid user_uid
    user_uid="$(id -u)"
    work="$(mktemp -d "${TMPDIR:-/tmp}/dashhub-server-update.XXXXXX")" || die "could not create a temporary folder. Nothing was changed."
    chmod 755 "$work"
    cp -Rp "$tmp/server/." "$work"
    cp -R "$work/units" "$work/units.before"
    local tmp="$work"
    : >"$tmp/update.log"
    {
      declare -p tmp user_uid owner_path server_unit server_root server_file server_python server_uid server_tag server_before \
        server_active server_guide c_ok c_warn c_off
      declare -f info ok caution quietly as_owner server_git server_property put_units restart_server install_server_packages \
        update_server restore_checkout restore_server undo_server_update run_server_update
      echo "run_server_update >>'$tmp/update.log' 2>&1"
    } >"$tmp/update.sh"
    # As a service: a closed SSH session, Ctrl+C or a sudo that asks for the password again cannot stop it half way.
    quietly sudo systemd-run --quiet --collect --unit="$server_update" --uid=0 --property=TimeoutStopSec=5min bash "$tmp/update.sh" </dev/null \
      || die "the update of DashHub Server could not be started. Nothing was changed."
    info "It goes on if you press Ctrl+C or close this terminal. Its log: $tmp/update.log"
    info "To stop it and put the previous version back: sudo systemctl stop $server_update"
    pid="$(server_property MainPID "$server_update")"
    if [ "${pid:-0}" = 0 ]; then cat "$tmp/update.log"; else tail -n +1 -f --pid="$pid" "$tmp/update.log"; fi
    [ -e "$tmp/updated" ] || die "DashHub Server could not be updated (see above)."
    rm -rf "$tmp"
  }

  fetch_linux() { # sets $asset
    step "Downloading DashHub $ver ($fmt)"
    case "$fmt" in
      deb) asset="$(pick_asset "DashHub_${ver}_amd64.deb" 'DashHub_*_amd64.deb')" || die "release $ver has no .deb. Try --format appimage." ;;
      rpm) asset="$(pick_asset "DashHub-${ver}-1.x86_64.rpm" 'DashHub-*.x86_64.rpm')" || die "release $ver has no .rpm. Try --format appimage." ;;
      appimage) asset="$(pick_asset "DashHub_${ver}_amd64.AppImage" 'DashHub_*_amd64.AppImage')" || die "release $ver has no AppImage." ;;
    esac
    fetch_verified "$asset"
  }

  preview_linux() { # preview_linux title -> what an install would do, for --dry-run and before an update from an old version
    local dry=1
    if [ "$fmt" = appimage ]; then check_fuse "$pm"; check_egl "$pm"; offer_udev; fi
    offer_tools_linux "$pm"
    step "$1"
    [ -z "$switching" ] || info "Would remove the $switching install of DashHub (settings stay)."
    info 'Would close DashHub if it is running.'
    case "$fmt" in
      deb) info "Would run: sudo apt-get install ./$asset" ;;
      rpm) info "Would install $asset with sudo (${pm:-rpm})" ;;
      appimage)
        info "Would install $appimage, link it as $bin_link and add a menu entry."
        [ ! -d "$source_lib" ] || info "Would remove the copy built from source ($source_lib)." ;;
    esac
    [ "$start" = 0 ] || info 'Would start DashHub.'
  }

  install_deb() {
    need_sudo 'Installing the .deb' optional || return 1
    chmod 755 "$tmp"; chmod 644 "$tmp/$asset"   # apt reads local files as its _apt user
    info "Installing $asset with apt. The first time, apt also installs the libraries DashHub needs (WebKitGTK ...),"
    info 'which can take a few minutes.'
    if apt_install_file "$tmp/$asset"; then return 0; fi
    # stale package lists can name dependency versions the mirrors no longer have
    info 'Refreshing the package lists and trying again ...'
    quietly sudo env DEBIAN_FRONTEND=noninteractive apt-get update -q </dev/null || true
    apt_install_file "$tmp/$asset"
  }

  install_rpm() {
    local rpm_ver action=install
    need_sudo 'Installing the .rpm' optional || return 1
    rpm_ver="$(rpm -qp --qf '%{VERSION}' "$tmp/$asset" 2>/dev/null)" || rpm_ver="$ver"
    if [ "$installed_format" = rpm ] && [ -n "$installed_ver" ]; then
      if [ "$installed_ver" = "$rpm_ver" ]; then action=reinstall
      elif version_lt "$rpm_ver" "$installed_ver"; then action=downgrade; fi
    fi
    info "Installing $asset ($action). The first time, the libraries DashHub needs are installed too."
    case "$pm" in
      dnf) sudo dnf "$action" -y "$tmp/$asset" </dev/null ;;
      zypper) sudo zypper --non-interactive install --allow-unsigned-rpm --oldpackage --force "$tmp/$asset" </dev/null ;;
      *) sudo rpm -U --replacepkgs --oldpackage "$tmp/$asset" </dev/null ;;
    esac
  }

  install_linux() {
    step 'Checking this computer'
    linux_detect
    detect_server
    if [ "$server_found" = 1 ] && [ -z "$installed_format$format$version" ] && [ ! -d "$source_lib" ]; then
      ok 'DashHub Server is here, without the desktop app'
      if [ -n "$server_root" ]; then preview_server; fi
      if [ "$dry" = 1 ]; then
        step 'Dry run finished'
        info 'Would then ask whether to install the desktop app too (no by default).'
        info 'Nothing was changed.'
        return 0
      fi
      if [ -n "$server_tag" ]; then
        if ! ask 'Do it now?' y; then info 'Nothing was changed.'; return 0; fi
        migrate_server
      fi
      server_root="" server_tag=""
      case "$(uname -m)" in x86_64|amd64) ;; *) return 0 ;; esac
      if ! ask 'Install the DashHub desktop app on this computer too?' n; then
        info 'To install it later, run this again and answer yes, or add --format deb, rpm or appimage.'
        return 0
      fi
    fi
    case "$(uname -m)" in
      x86_64|amd64) arch=x64 ;;
      aarch64|arm64) die "DashHub has no Linux build for ARM (aarch64) yet; only x86_64 is released. See https://github.com/$repo/blob/main/docs/development/building-desktop.md to build it yourself." ;;
      *) die "DashHub has no Linux build for this processor ($(uname -m)); only x86_64 is released." ;;
    esac
    if [ -f /etc/alpine-release ] || case "$(ldd --version 2>&1 || true)" in *musl*) true ;; *) false ;; esac; then
      die "DashHub's Linux builds need glibc; musl systems such as Alpine are not supported."
    fi
    local pm glibc
    # the release is built on Ubuntu 22.04 (.github/workflows/release.yml)
    glibc="$(getconf GNU_LIBC_VERSION 2>/dev/null | sed -n 's/^glibc //p')" || glibc=""
    if [ -n "$glibc" ] && version_lt "$glibc" 2.35; then
      die "DashHub needs glibc 2.35 or later (Ubuntu 22.04, Debian 12, Fedora 36, openSUSE Leap 15.6, RHEL 10 or newer), and this system has $glibc. Update it, or run the DashHub server with Docker: https://github.com/$repo/blob/main/docs/server/quick-start.md"
    fi
    if [ -e /etc/NIXOS ]; then die "NixOS does not run other distributions' programs as they are. Download the AppImage from https://github.com/$repo/releases and start it with appimage-run."; fi
    pm="$(linux_pm)"
    ok "Linux $(uname -r), x86_64${pm:+, package manager: $pm}"
    case "$installed_format" in
      deb|rpm) ok "DashHub ${installed_ver:+$installed_ver }is installed ($installed_format package $installed_pkg)" ;;
      appimage) ok "DashHub is installed (AppImage: $installed_appimage)" ;;
    esac
    if [ -d "$source_lib" ]; then info "Found a copy built from source in $source_lib."; fi

    local fmt="$format" auto=0
    if [ -z "$fmt" ]; then
      if [ -n "$installed_format" ]; then fmt="$installed_format"
      else
        case "$pm" in apt-get) fmt=deb ;; dnf|zypper) fmt=rpm ;; *) fmt=appimage ;; esac
        auto=1
      fi
    fi
    if [ "$fmt" = deb ] && ! have apt-get; then die "the .deb needs apt (apt-get). Use --format appimage instead."; fi
    if [ "$fmt" = rpm ] && ! have dnf && ! have zypper && ! have rpm; then die "the .rpm needs dnf, zypper or rpm. Use --format appimage instead."; fi
    local switching=""
    if [ -n "$installed_format" ] && [ "$installed_format" != "$fmt" ]; then switching="$installed_format"; fi
    if [ "$fmt" = appimage ] && [ "$installed_format" = appimage ] && [ -n "$installed_appimage" ]; then appimage="$installed_appimage"; fi

    find_release
    if [ -n "$switching" ]; then info "Switching from the $switching install to the $fmt. Settings stay."
    elif [ -n "$installed_ver" ] && [ "$installed_ver" = "$ver" ]; then info "DashHub $ver is already installed: it is reinstalled (repair). Settings stay."
    elif [ -n "$installed_ver" ]; then info "Updating from $installed_ver. Settings stay."; fi

    local asset
    fetch_linux
    if [ "$fmt" = appimage ] && cmp -s "$tmp/$asset" "$appimage"; then seen_ver="$ver"; fi

    if [ -n "$server_root" ]; then preview_server; fi
    local previewed=0
    if [ "$dry" = 1 ]; then preview_linux 'Dry run finished'; info 'Nothing was changed.'; return 0; fi
    if [ -n "$server_tag" ] || { is_old "${installed_ver:-$seen_ver}" && ! is_old "$ver"; }; then
      preview_linux "Preview of the update${installed_ver:+ from DashHub $installed_ver} to $ver"
      if ! ask 'Do it now?' y; then info 'Nothing was changed.'; return 0; fi
      previewed=1
    fi
    if [ -n "$server_tag" ]; then migrate_server; fi

    if [ -n "$switching" ] && [ "$previewed" = 0 ]; then
      caution "DashHub is installed as $switching; two copies would fight over the same settings and port."
      ask "Remove the $switching install first (settings stay)?" y || die "two installs of DashHub would conflict. Run again without --format to update the $switching install."
    fi
    if [ "$fmt" = appimage ]; then check_fuse "$pm"; check_egl "$pm"; fi

    step "Installing DashHub $ver"
    stop_app_linux
    if [ "$switching" = deb ] || [ "$switching" = rpm ]; then remove_linux_package "$switching"; fi
    if [ "$switching" = appimage ]; then remove_appimage; fi
    local bin
    case "$fmt" in
      deb|rpm)
        bin=/usr/bin/dashhub
        if ! "install_$fmt"; then
          [ "$auto" = 1 ] || die "$asset could not be installed (see the messages above)."
          caution "The .$fmt could not be installed here. The AppImage carries its own libraries and needs no root."
          ask 'Install the AppImage instead?' y || die "$asset could not be installed (see the messages above)."
          fmt=appimage
          fetch_linux
          check_fuse "$pm"; check_egl "$pm"
        fi ;;
    esac
    case "$fmt" in
      appimage)
        mkdir -p "$(dirname "$appimage")" "$(dirname "$bin_link")"
        rm -f "$appimage.new"
        if ! cp "$tmp/$asset" "$appimage.new" || ! chmod 755 "$appimage.new"; then rm -f "$appimage.new"; die "could not write $appimage.new."; fi
        # a rename: a running copy keeps its old file, and a failed copy never leaves half an AppImage
        mv -f "$appimage.new" "$appimage" || { rm -f "$appimage.new"; die "could not replace $appimage."; }
        remove_source_install
        ln -sfn "$appimage" "$bin_link"
        ok "$appimage"
        ok "Command: $bin_link"
        write_desktop_entry "$appimage"
        case ":$PATH:" in *":$HOME/.local/bin:"*) ;; *) caution "$HOME/.local/bin is not in your PATH, so the dashhub command needs its full path (the menu entry works)." ;; esac
        bin="$appimage" ;;
    esac
    ok "DashHub $ver installed"
    if [ "$fmt" != appimage ] && [ -d "$source_lib" ]; then
      caution "A copy built from source is still in $source_lib: remove it with sh tools/local-install/install-linux.sh --uninstall"
    fi
    if [ "$fmt" = appimage ]; then offer_udev; fi
    offer_tools_linux "$pm"

    start_app_linux "$bin"
    good_to_know
  }

  wait_for_server() {
    local settings port i=0
    settings="$(main_data_dir)/settings.json"
    while [ "$i" -lt 60 ]; do
      port="$(grep -o '"port"[[:space:]]*:[[:space:]]*[0-9]*' "$settings" 2>/dev/null | head -n1 | grep -o '[0-9]*$')" || port=""
      if [ -n "$port" ] && [ "$port" != 0 ] && have curl && curl -fsS --max-time 2 "http://127.0.0.1:$port/api/ping" >/dev/null 2>&1; then
        return 0
      fi
      sleep 1; i=$((i + 1))
    done
    return 1
  }

  report_start() {
    if wait_for_server; then ok 'DashHub is running. Its window and tray icon are on your desktop.'
    else caution "DashHub was started but its server did not answer yet. Its log: $(main_data_dir)/dashhub.log"; fi
  }

  start_app_linux() {
    if [ "$start" = 0 ]; then step 'Done (not started)'; info "Start DashHub from your applications menu, or with: $1"; return 0; fi
    step 'Starting DashHub'
    if [ -z "${DISPLAY:-}${WAYLAND_DISPLAY:-}" ]; then
      info 'No graphical session here: start DashHub from your applications menu once you are logged in to your desktop.'
      return 0
    fi
    local args=()
    if [ "$was_running" = 1 ]; then args=(--hidden); fi   # it was in the tray: back to the tray
    if have setsid; then setsid -f "$1" "${args[@]}" </dev/null >/dev/null 2>&1 || true
    else nohup "$1" "${args[@]}" </dev/null >/dev/null 2>&1 & fi
    report_start
  }

  remove_linux_package() {
    need_sudo "Removing the DashHub package ($installed_pkg)"
    if [ "$1" = deb ]; then
      quietly sudo env DEBIAN_FRONTEND=noninteractive apt-get remove -y -q "$installed_pkg" </dev/null \
        || quietly sudo dpkg -r "$installed_pkg" </dev/null || die "the package $installed_pkg could not be removed."
    elif [ "$(linux_pm)" = dnf ]; then quietly sudo dnf remove -y "$installed_pkg" </dev/null || die "the package $installed_pkg could not be removed."
    elif [ "$(linux_pm)" = zypper ]; then quietly sudo zypper --non-interactive remove "$installed_pkg" </dev/null || die "the package $installed_pkg could not be removed."
    else quietly sudo rpm -e "$installed_pkg" </dev/null || die "the package $installed_pkg could not be removed."; fi
    ok "Removed the $1 package $installed_pkg"
  }

  remove_appimage() {
    local target="${installed_appimage:-$appimage}"
    rm -f "$target" "$target.new"
    rmdir "$appimage_dir" 2>/dev/null || true
    if [ -L "$bin_link" ]; then rm -f "$bin_link"; fi
    rm -f "$desktop_file" "$icon_file"
    have update-desktop-database && update-desktop-database -q "$(dirname "$desktop_file")" 2>/dev/null || true
    ok "Removed the AppImage ($target) and its menu entry"
  }

  uninstall_linux() {
    linux_detect
    local found=0
    [ -z "$installed_format" ] || found=1
    [ ! -d "$source_lib" ] || found=1
    [ ! -f "$autostart_file" ] || found=1
    step 'Uninstalling DashHub'
    case "$installed_format" in
      deb|rpm) info "Installed as the $installed_format package $installed_pkg ${installed_ver}" ;;
      appimage) info "Installed as an AppImage: $installed_appimage" ;;
    esac
    [ ! -d "$source_lib" ] || info "A copy built from source: $source_lib"
    if [ "$found" = 0 ] && [ "$purge" = 0 ]; then ok 'DashHub is not installed for this account. Nothing to do.'; return 0; fi
    hooks_note
    confirm_uninstall || return 0
    stop_app_linux
    case "$installed_format" in
      deb|rpm) remove_linux_package "$installed_format" ;;
      appimage) remove_appimage ;;
    esac
    if [ -d "$source_lib" ]; then
      remove_source_install
      rm -f "$HOME/.local/share/applications/dashhub.desktop" "$HOME/.local/share/icons/hicolor/128x128/apps/dashhub.png"
    fi
    if [ -f "$autostart_file" ]; then rm -f "$autostart_file"; ok 'Removed the start-at-login entry'; fi
    if [ -f "$udev_rule" ]; then
      if ask "Remove the udev rule $udev_rule (sudo)?" y; then
        if need_sudo 'Removing the udev rule' optional && sudo rm -f "$udev_rule" </dev/null; then
          sudo udevadm control --reload-rules </dev/null 2>/dev/null || true
          ok "Removed $udev_rule"
        fi
      fi
    fi
    purge_data
    uninstall_done
  }

  # ---- macOS --------------------------------------------------------------------------------------------------------
  local mac_app="" launch_agent="$HOME/Library/LaunchAgents/DashHub.plist"

  running_mac_app() { # the DashHub.app this account runs, outside disk images and App Translocation
    ps -x -o command= 2>/dev/null | sed -n 's#^\(/.*/DashHub\.app\)/Contents/MacOS/.*#\1#p' \
      | grep -v -e '^/Volumes/' -e '/AppTranslocation/' | head -n1 || true
  }

  find_mac_app() {
    local running
    running="$(running_mac_app)"
    if [ -n "$running" ] && [ -d "$running" ]; then printf '%s' "$running"; return; fi
    if [ -d /Applications/DashHub.app ]; then printf '%s' /Applications/DashHub.app; return; fi
    if [ -d "$HOME/Applications/DashHub.app" ]; then printf '%s' "$HOME/Applications/DashHub.app"; return; fi
  }

  mac_version_of() {
    /usr/libexec/PlistBuddy -c 'Print CFBundleShortVersionString' "$1/Contents/Info.plist" 2>/dev/null || true
  }

  stop_app_mac() {
    local i=0 me
    me="$(id -u)"
    pgrep -u "$me" -f 'DashHub\.app/Contents/MacOS/' >/dev/null 2>&1 || return 0
    was_running=1
    info 'Quitting the running DashHub ...'
    osascript -e "quit app id \"$app_id\"" >/dev/null 2>&1 || true
    while pgrep -u "$me" -f 'DashHub\.app/Contents/MacOS/' >/dev/null 2>&1 && [ "$i" -lt 40 ]; do sleep 0.25; i=$((i + 1)); done
    pkill -u "$me" -f 'DashHub\.app/Contents/MacOS/' 2>/dev/null || true
    sleep 1
    pkill -u "$me" -f 'DashHub\.app/Contents/Resources/server/dashhub-server' 2>/dev/null || true
  }

  preview_macos() {
    local dry=1
    step "$1"
    info 'Would quit DashHub if it is running.'
    offer_tools_macos
    info "Would install DashHub $ver as $dest${mac_app:+ (replacing the current one; settings stay)}."
    [ "$start" = 0 ] || info 'Would start DashHub.'
  }

  install_macos() {
    step 'Checking this Mac'
    # a shell under Rosetta reports x86_64 on Apple silicon; the native build is the right one
    if [ "$(sysctl -n hw.optional.arm64 2>/dev/null || echo 0)" = 1 ]; then arch=aarch64; else arch=x64; fi
    local installed_ver=""
    mac_app="$(find_mac_app)"
    if [ -n "$mac_app" ]; then installed_ver="$(mac_version_of "$mac_app")"; fi
    ok "macOS $(sw_vers -productVersion 2>/dev/null), $([ "$arch" = aarch64 ] && echo 'Apple silicon' || echo Intel)"
    if [ -n "$mac_app" ]; then ok "DashHub ${installed_ver:+$installed_ver }is installed in $mac_app"; fi

    local dest="$mac_app"
    if [ -z "$dest" ]; then
      if [ -w /Applications ]; then dest=/Applications/DashHub.app; else dest="$HOME/Applications/DashHub.app"; fi
    fi
    local parent
    parent="$(dirname "$dest")"
    if [ -d "$parent" ] && [ ! -w "$parent" ]; then
      die "DashHub is in $parent, which this account cannot change. Run the installer from an administrator account, or move DashHub.app to ~/Applications first."
    fi

    find_release
    if [ -n "$installed_ver" ] && [ "$installed_ver" = "$ver" ]; then info "DashHub $ver is already installed: it is reinstalled (repair). Settings stay."
    elif [ -n "$installed_ver" ]; then info "Updating from $installed_ver. Settings stay."; fi

    step "Downloading DashHub $ver ($([ "$arch" = aarch64 ] && echo 'Apple silicon' || echo Intel))"
    local asset src
    mkdir -p "$tmp/app"
    if asset="$(pick_asset "DashHub_${arch}.app.tar.gz" "DashHub_${arch}.app.tar.gz")"; then
      fetch_verified "$asset"
      tar -xzf "$tmp/$asset" -C "$tmp/app" || die "$asset could not be unpacked."
    elif asset="$(pick_asset "DashHub_${ver}_${arch}.dmg" "DashHub_*_${arch}.dmg")"; then
      fetch_verified "$asset"
      mkdir -p "$tmp/mnt"
      hdiutil attach -nobrowse -readonly -noautoopen -quiet -mountpoint "$tmp/mnt" "$tmp/$asset" \
        || die "$asset could not be opened."
      ditto "$tmp/mnt/DashHub.app" "$tmp/app/DashHub.app" || { hdiutil detach -quiet "$tmp/mnt" || true; die "DashHub.app could not be copied out of $asset."; }
      hdiutil detach -quiet "$tmp/mnt" || hdiutil detach -force -quiet "$tmp/mnt" || true
    else
      die "release $ver has no macOS build for this Mac ($arch)."
    fi
    src="$tmp/app/DashHub.app"
    [ -d "$src/Contents/MacOS" ] || die "the download does not contain DashHub.app."
    xattr -dr com.apple.quarantine "$src" 2>/dev/null || true
    if codesign --verify --deep --strict "$src" >/dev/null 2>&1; then ok 'Its code signature is intact'
    else caution 'codesign could not verify the app'"'"'s signature; macOS may refuse to open it.'; fi

    if [ "$dry" = 1 ]; then preview_macos 'Dry run finished'; info 'Nothing was changed.'; return 0; fi
    if is_old "$installed_ver" && ! is_old "$ver"; then
      preview_macos "Preview of the update from DashHub $installed_ver to $ver"
      if ! ask 'Do it now?' y; then info 'Nothing was changed.'; return 0; fi
    fi

    step "Installing to $dest"
    stop_app_mac
    mkdir -p "$parent" || die "could not create $parent."
    local new="$dest.new" old="$dest.old"
    rm -rf "$new" "$old"
    ditto "$src" "$new" || { rm -rf "$new"; die "could not copy DashHub to $parent."; }
    xattr -dr com.apple.quarantine "$new" 2>/dev/null || true
    if [ -e "$dest" ]; then mv "$dest" "$old" || { rm -rf "$new"; die "could not move the current DashHub aside; it was left as it was."; }; fi
    if ! mv "$new" "$dest"; then
      if [ -e "$old" ]; then mv "$old" "$dest" || true; fi
      rm -rf "$new"
      die "installing failed; the previous version was put back."
    fi
    rm -rf "$old"
    ok "DashHub $ver installed in $dest"
    info 'DashHub is signed ad hoc, not with an Apple Developer ID; this installer removed the download quarantine,'
    info 'so macOS does not ask you to confirm the first launch.'
    if [ -n "$mac_app" ]; then
      caution 'macOS ties the Accessibility permission to each ad hoc build, so after an update the keyboard and mouse'
      caution 'actions may stop working. Then, in System Settings > Privacy & Security > Accessibility, remove DashHub'
      caution 'with the minus button and add it again (or switch it off and on).'
    fi

    offer_tools_macos

    if [ "$start" = 0 ]; then step 'Done (not started)'; info "Start DashHub from Launchpad or with: open \"$dest\""
    else
      step 'Starting DashHub'
      if [ "$was_running" = 1 ]; then open "$dest" --args --hidden || caution 'DashHub could not be started.'
      else open "$dest" || caution 'DashHub could not be started.'; fi
      report_start
    fi
    good_to_know
  }

  uninstall_macos() {
    local apps="" a
    for a in "$(running_mac_app)" /Applications/DashHub.app "$HOME/Applications/DashHub.app"; do
      if [ -n "$a" ] && [ -d "$a" ]; then
        case "$apps" in *"$a"*) ;; *) apps="${apps}${a}"$'\n' ;; esac
      fi
    done
    step 'Uninstalling DashHub'
    if [ -z "$apps" ] && [ ! -f "$launch_agent" ] && [ "$purge" = 0 ]; then ok 'DashHub is not installed for this account. Nothing to do.'; return 0; fi
    if [ -n "$apps" ]; then printf '%s' "$apps" | while IFS= read -r a; do info "Installed: $a"; done; fi
    hooks_note
    confirm_uninstall || return 0
    stop_app_mac
    if [ -f "$launch_agent" ]; then
      launchctl unload "$launch_agent" 2>/dev/null || true
      rm -f "$launch_agent"
      ok 'Removed the start-at-login item'
    fi
    if [ -n "$apps" ]; then
      while IFS= read -r a; do
        [ -n "$a" ] || continue
        if rm -rf "$a" 2>/dev/null && [ ! -e "$a" ]; then ok "Removed $a"
        else caution "$a could not be removed by this account: drag it to the Trash."; fi
      done <<<"$apps"
    fi
    purge_data
    uninstall_done
  }

  # ---- shared -------------------------------------------------------------------------------------------------------
  confirm_uninstall() {
    if [ "$dry" = 1 ]; then
      info 'Dry run: would quit DashHub and remove it, its menu entry and its start-at-login entry.'
      if [ "$purge" = 0 ]; then info 'Would ask whether to delete your data too.'; else data_dirs | while IFS= read -r d; do [ ! -e "$d" ] || info "Would delete $d"; done; fi
      info 'Nothing was changed.'
      return 1
    fi
    if ! ask 'Uninstall DashHub?' y; then info 'Nothing was changed.'; return 1; fi
    if [ "$purge" = 0 ] && ask 'Delete your data too (settings, pages, uploads)? This cannot be undone.' n; then purge=1; fi
  }

  purge_data() {
    local d
    if [ "$purge" = 0 ]; then
      info "Your settings and pages stay in $(main_data_dir) (delete that folder if you no longer need them)."
      return 0
    fi
    while IFS= read -r d; do
      if [ -e "$d" ]; then rm -rf "$d" && ok "Deleted $d"; fi
    done < <(data_dirs)
  }

  uninstall_done() {
    step 'DashHub is uninstalled'
    info "Reinstall any time: curl -fsSL https://raw.githubusercontent.com/$repo/main/install.sh | bash"
  }

  good_to_know() {
    step 'Good to know'
    info 'On first launch, the setup assistant finds your screen and builds your first pages.'
    info 'DashHub updates itself (Settings > Restart to update). Run this installer again any time to repair it.'
    info "Settings and pages: $(main_data_dir)"
    info "Uninstall: curl -fsSL https://raw.githubusercontent.com/$repo/main/uninstall.sh | bash"
  }

  # ---- main ---------------------------------------------------------------------------------------------------------
  while [ $# -gt 0 ]; do
    case "$1" in
      --yes|-y) yes=1 ;;
      --version) [[ $# -ge 2 && -n $2 && $2 != -* ]] || die "--version needs a value, for example --version 0.3.6"; version="$2"; shift ;;
      --version=*) version="${1#*=}" ;;
      --format) [[ $# -ge 2 ]] || die "--format needs deb, rpm or appimage"; format="$2"; shift ;;
      --format=*) format="${1#*=}" ;;
      --no-start) start=0 ;;
      --dry-run) dry=1 ;;
      --uninstall) uninstall=1 ;;
      --purge) purge=1 ;;
      -h|--help) usage; return 0 ;;
      *) die "unknown option: $1 (see --help)" ;;
    esac
    shift
  done
  if [ -n "$version" ] && ! [[ ${version#v} =~ ^[0-9]+\.[0-9]+\.[0-9]+(-[0-9A-Za-z.]+)?$ ]]; then
    die "--version needs a release number such as 0.3.6 (got '$version')."
  fi
  format="$(printf '%s' "$format" | tr '[:upper:]' '[:lower:]')"
  case "$format" in ""|deb|rpm|appimage) ;; *) die "--format must be deb, rpm or appimage." ;; esac
  [ "$purge" = 0 ] || [ "$uninstall" = 1 ] || die "--purge goes with --uninstall."
  [[ $repo =~ ^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$ ]] || die "DASHHUB_REPO must look like owner/name."

  case "$(uname -s)" in
    Linux) os=linux ;;
    Darwin) os=macos ;;
    *) die "this installer is for Linux and macOS. On Windows, run in PowerShell: irm https://raw.githubusercontent.com/$repo/main/install.ps1 | iex" ;;
  esac
  [ -z "$format" ] || [ "$os" = linux ] || die "--format is for Linux only."
  [ "$(id -u)" != 0 ] || die "do not run the installer as root or with sudo. DashHub runs as you (its settings and start-at-login belong to your account); the installer asks for sudo itself when it needs it."

  printf '\n%sDashHub %s%s\n' "$c_step" "$([ "$uninstall" = 1 ] && echo uninstaller || echo installer)" "$c_off"
  if [ "$repo" != alexistb2904/DashHub ]; then caution "Using the releases of $repo (DASHHUB_REPO)."; fi
  if [ "$dry" = 1 ] && [ "$uninstall" = 1 ]; then printf '%sDry run: shows what would be removed, changes nothing.%s\n' "$c_warn" "$c_off"
  elif [ "$dry" = 1 ]; then printf '%sDry run: downloads and checks everything, changes nothing.%s\n' "$c_warn" "$c_off"; fi

  tmp="$(mktemp -d "${TMPDIR:-/tmp}/dashhub-install.XXXXXX")" || die "could not create a temporary folder."
  # shellcheck disable=SC2064 # $tmp is expanded now, on purpose: the local variable is gone when the trap runs
  trap "rm -rf '$tmp'" EXIT

  if [ "$uninstall" = 1 ]; then
    if [ "$os" = linux ]; then uninstall_linux; else uninstall_macos; fi
    return 0
  fi

  have curl || have wget || die "curl or wget is needed to download DashHub."
  have awk || die "awk is needed to read the release checksums. Install it with your package manager (gawk)."
  have sha256sum || have shasum || die "sha256sum (coreutils) or shasum is needed to check the download."
  if [ "$os" = linux ]; then install_linux; else install_macos; fi
}

# Everything runs from here, so a download cut off half way cannot run half a script.
dashhub_install "$@"
