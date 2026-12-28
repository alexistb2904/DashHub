#!/usr/bin/env bash
# DashHub uninstaller for Linux and macOS: asks before removing DashHub, then whether to delete your data too.
#
#   curl -fsSL https://raw.githubusercontent.com/alexistb2904/DashHub/main/uninstall.sh | bash
#
# Options, after "bash -s --":
#   --yes       ask nothing: remove DashHub and keep your data
#   --purge     delete your data (settings, pages, uploads) without the second question
#   --dry-run   show what would be removed, change nothing
#
# It runs install.sh --uninstall, from the same folder or from GitHub.

dashhub_uninstall() { # dashhub_uninstall this-file option...
  set -euo pipefail
  local repo="${DASHHUB_REPO:-alexistb2904/DashHub}" here="$1" url script
  shift
  # a piped script has no file: whatever install.sh is in the current folder is not ours
  if [ -n "$here" ] && [ -f "$(dirname "$here")/install.sh" ]; then
    bash "$(dirname "$here")/install.sh" --uninstall "$@"
    return
  fi
  url="https://raw.githubusercontent.com/$repo/main/install.sh"
  if command -v curl >/dev/null 2>&1; then script="$(curl -fsSL --proto '=https' --retry 3 "$url")" || script=""
  else script="$(wget -q --https-only -O - "$url")" || script=""; fi
  if [ -z "$script" ]; then
    printf 'Uninstall stopped: %s could not be downloaded. Check the internet connection. Nothing was changed.\n' "$url" >&2
    return 1
  fi
  bash -s -- --uninstall "$@" <<<"$script"
}

dashhub_uninstall "${BASH_SOURCE[0]:-}" "$@"
