#!/usr/bin/env bash
# Stops and removes the DashHub Legacy Companion renderer user service.
set -euo pipefail

APP_DIR="$HOME/.local/share/dashhub-legacy-companion/app"
UNIT_DIR="$HOME/.config/systemd/user"
UNIT="$UNIT_DIR/dashhub-legacy-renderer.service"
PURGE=0
NO_FIREWALL=0
for arg in "$@"; do
  case "$arg" in
    --purge) PURGE=1 ;;
    --no-firewall) NO_FIREWALL=1 ;;
    -h|--help)
      echo "Usage: ./uninstall.sh [--purge] [--no-firewall]"
      exit 0
      ;;
  esac
done

systemctl --user disable --now dashhub-legacy-renderer.service >/dev/null 2>&1 || true
rm -f "$UNIT"
systemctl --user daemon-reload >/dev/null 2>&1 || true
rm -rf "$APP_DIR"

PORT=41080
CFG="$HOME/.config/dashhub-legacy-companion/config.json"
if [ -f "$CFG" ]; then
  PORT="$(python3 -c 'import json,sys; print(int(json.load(open(sys.argv[1])).get("port",41080)))' "$CFG" 2>/dev/null || echo 41080)"
fi

if [ "$NO_FIREWALL" -eq 0 ] && [ -f /etc/nftables.conf ]; then
  sudo python3 - "$PORT" <<'PY' || echo "Warning: could not update nftables; remove the tcp dport rule manually." >&2
import sys
from pathlib import Path
port = sys.argv[1]
p = Path('/etc/nftables.conf')
s = p.read_text(encoding='utf-8')
lines = [l for l in s.splitlines() if not (f'tcp dport {port} ' in l and 'DashHub Legacy' in l)]
if len(lines) != len(s.splitlines()):
    p.write_text('\n'.join(lines) + '\n', encoding='utf-8')
    print('removed firewall rules for port', port)
else:
    print('no DashHub Legacy firewall rules found')
PY
  sudo nft -f /etc/nftables.conf >/dev/null 2>&1 || true
fi

echo "DashHub Legacy Companion renderer removed."
if [ "$PURGE" -eq 1 ]; then
  rm -rf "$HOME/.local/share/dashhub-legacy-companion" "$HOME/.config/dashhub-legacy-companion"
  echo "Config, paired devices and Chrome profile purged."
else
  echo "Config and paired devices kept in ~/.config/dashhub-legacy-companion and ~/.local/share/dashhub-legacy-companion."
fi
