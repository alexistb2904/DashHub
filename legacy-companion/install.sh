#!/usr/bin/env bash
# Installs the DashHub Legacy Companion renderer as a systemd --user service.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APP_DIR="$HOME/.local/share/dashhub-legacy-companion/app"
UNIT_DIR="$HOME/.config/systemd/user"
UNIT="$UNIT_DIR/dashhub-legacy-renderer.service"
CONFIG_DIR="$HOME/.config/dashhub-legacy-companion"
CONFIG_FILE="$CONFIG_DIR/config.json"
NO_FIREWALL=0
DASHHUB_URL_ARG=""
for arg in "$@"; do
  case "$arg" in
    --no-firewall) NO_FIREWALL=1 ;;
    --dashhub-url=*) DASHHUB_URL_ARG="${arg#*=}" ;;
    -h|--help)
      echo "Usage: ./install.sh [--dashhub-url=http://PC-IP:PORT/] [--no-firewall]"
      echo "Installs the renderer user service, copies server files, and adds the nftables rule for its port."
      exit 0
      ;;
  esac
done

NODE_BIN="$(command -v node || true)"
if [ -z "$NODE_BIN" ]; then
  echo "node was not found in PATH. Install Node.js 20+ and run again." >&2
  exit 1
fi

detect_dashhub_url() {
  if [ -n "$DASHHUB_URL_ARG" ]; then printf '%s\n' "$DASHHUB_URL_ARG"; return 0; fi
  if [ -n "${DASHHUB_LEGACY_DASHHUB_URL:-}" ]; then printf '%s\n' "$DASHHUB_LEGACY_DASHHUB_URL"; return 0; fi
  local ip="" port=""
  ip="$(ip -4 route get 1.1.1.1 2>/dev/null | awk '{for (i=1; i<=NF; i++) if ($i=="src") { print $(i+1); exit }}' || true)"
  if [ -z "$ip" ]; then
    ip="$(hostname -I 2>/dev/null | awk '{print $1}' || true)"
  fi
  local settings
  for settings in \
    "$HOME/.local/share/com.dashhub.desktop/settings.json" \
    "$HOME/Library/Application Support/com.dashhub.desktop/settings.json"; do
    if [ -f "$settings" ]; then
      port="$(python3 -c 'import json,sys; print(int(json.load(open(sys.argv[1])).get("port",0) or 0))' "$settings" 2>/dev/null || true)"
      [ -n "$port" ] && [ "$port" != "0" ] && break
      port=""
    fi
  done
  if [ -n "$ip" ] && [ -n "$port" ]; then
    printf 'http://%s:%s/\n' "$ip" "$port"
  fi
}

mkdir -p "$APP_DIR" "$UNIT_DIR"
rm -rf "$APP_DIR/server"
cp -a "$ROOT/server" "$APP_DIR/server"
chmod +x "$APP_DIR/server/renderer.mjs"

if [ ! -f "$CONFIG_FILE" ]; then
  URL="$(detect_dashhub_url)"
  if [ -n "$URL" ]; then
    mkdir -p "$CONFIG_DIR"
    printf '{\n  "dashhubUrl": "%s"\n}\n' "$URL" > "$CONFIG_FILE"
    chmod 600 "$CONFIG_FILE"
    echo "Configured dashhubUrl=$URL"
  fi
fi

PORT="$(python3 - "$CONFIG_FILE" <<'PY'
import json, os, sys
path = sys.argv[1]
if os.path.isfile(path):
    try:
        print(int(json.load(open(path, encoding="utf-8")).get("port", 41080)))
    except Exception:
        print(41080)
else:
    print(41080)
PY
)"

sed -e "s|@NODE@|$NODE_BIN|g" -e "s|@APP_DIR@|$APP_DIR|g" \
  "$ROOT/systemd/dashhub-legacy-renderer.service.in" > "$UNIT"

systemctl --user daemon-reload
systemctl --user enable dashhub-legacy-renderer.service >/dev/null
systemctl --user restart dashhub-legacy-renderer.service
sleep 2

if [ "$NO_FIREWALL" -eq 0 ]; then
  if [ -x "$ROOT/scripts/allow-renderer-firewall.sh" ]; then
    sudo "$ROOT/scripts/allow-renderer-firewall.sh" "$PORT" || echo "Warning: firewall rule was not applied; run sudo $ROOT/scripts/allow-renderer-firewall.sh $PORT later." >&2
  fi
fi

echo ""
echo "DashHub Legacy Companion renderer installed."
echo "  Service: systemctl --user status dashhub-legacy-renderer"
echo "  Health:  curl http://127.0.0.1:$PORT/health"
if [ -f "$CONFIG_FILE" ]; then
  CODE="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1])).get("pairingCode",""))' "$CONFIG_FILE" 2>/dev/null || true)"
  URL="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1])).get("dashhubUrl",""))' "$CONFIG_FILE" 2>/dev/null || true)"
  echo "  Dashboard URL: ${URL:-see $CONFIG_FILE}"
  echo "  Pairing code: ${CODE:-see $CONFIG_FILE}"
else
  echo "  Config will be created on first start: $CONFIG_FILE"
  echo "  Re-run with --dashhub-url=http://PC-IP:PORT/ or edit the config before pairing."
fi
echo "  Allow the PC LAN address shown in dashhubUrl as a regular screen in DashHub (Settings -> Devices)."
