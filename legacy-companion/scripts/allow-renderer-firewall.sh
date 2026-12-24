#!/usr/bin/env bash
# Adds the DashHub Legacy renderer port to the host nftables firewall for the LAN interface and Tailscale.
# Usage: sudo scripts/allow-renderer-firewall.sh [PORT] [IFACE] [CIDR]
set -euo pipefail
PORT="${1:-41080}"
IFACE="${2:-}"
CIDR="${3:-}"
if [ "$(id -u)" -ne 0 ]; then
  echo "Run with sudo: sudo $0 [PORT] [IFACE] [CIDR]" >&2
  exit 1
fi
if ! [[ "$PORT" =~ ^[0-9]+$ ]]; then
  echo "Invalid port: $PORT" >&2
  exit 1
fi
if [ -z "$IFACE" ]; then
  IFACE="$(ip -4 route show default 2>/dev/null | awk '{for (i=1; i<=NF; i++) if ($i=="dev") { print $(i+1); exit }}')"
fi
if ! [[ "$IFACE" =~ ^[A-Za-z0-9_.-]+$ ]]; then
  IFACE=""
fi
if [ -z "$CIDR" ] && [ -n "$IFACE" ]; then
  CIDR="$(ip -4 route show dev "$IFACE" scope link 2>/dev/null | awk '{print $1; exit}')"
fi
if [ ! -f /etc/nftables.conf ]; then
  echo "/etc/nftables.conf not found; add a firewall rule for tcp dport $PORT manually." >&2
  exit 0
fi
if grep -q "tcp dport $PORT " /etc/nftables.conf; then
  echo "Firewall rule for port $PORT already present."
  exit 0
fi
cp -a /etc/nftables.conf "/etc/nftables.conf.bak-$(date +%s)"
python3 - "$PORT" "$IFACE" "$CIDR" <<'PY'
import sys
from pathlib import Path
port, iface, cidr = sys.argv[1], sys.argv[2], sys.argv[3]
p = Path('/etc/nftables.conf')
lines = p.read_text(encoding='utf-8').splitlines()
rules = []
if iface and cidr:
    rules.append(f'    iifname "{iface}" ip saddr {cidr} tcp dport {port} accept comment "allow DashHub Legacy from LAN"')
rules.append(f'    iifname "tailscale0" ip saddr 100.64.0.0/10 tcp dport {port} accept comment "allow DashHub Legacy over Tailscale"')
anchor = '    iif lo accept comment "allow from loopback"'
try:
    idx = next(i for i, l in enumerate(lines) if l.strip().startswith(anchor.strip())) + 1
except StopIteration:
    raise SystemExit('loopback anchor not found in /etc/nftables.conf')
lines[idx:idx] = rules
p.write_text('\n'.join(lines) + '\n', encoding='utf-8')
print('added firewall rules for tcp dport', port)
PY
nft -f /etc/nftables.conf
echo "nftables reloaded: port $PORT allowed on ${IFACE:-LAN} and tailscale0"
