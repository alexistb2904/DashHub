import ctypes
import ipaddress
import sys
import time

import psutil

TAILSCALE = ipaddress.ip_network("100.64.0.0/10")
VPN_WORDS = ("tailscale", "wireguard", "zerotier", "vpn", "tun", "tap", "wg", "ppp", "hamachi", "nord", "proton", "mullvad")


def kind_of(name, ip):
    lowered = name.lower()
    if "tailscale" in lowered or ipaddress.ip_address(ip) in TAILSCALE:
        return "tailscale"
    if any(word in lowered for word in VPN_WORDS):
        return "vpn"
    return "lan"


ADDRESS_ROW = 80
_listed = [None, 0.0, None]


def _signature():
    """Every address of this PC with its adapter, its prefix and its state, which tells an adapter that is down. None when Windows does not say."""
    table = ctypes.c_void_p()
    if ctypes.windll.iphlpapi.GetUnicastIpAddressTable(0, ctypes.byref(table)):
        return None
    try:
        rows = ctypes.string_at(table.value + 8, ctypes.c_ulong.from_address(table.value).value * ADDRESS_ROW)
    finally:
        ctypes.windll.iphlpapi.FreeMibTable(table)
    return [rows[i:i + 44] + rows[i + 60:i + 68] for i in range(0, len(rows), ADDRESS_ROW)]


def adapters():
    """psutil's statistics and addresses of every adapter. Windows takes 20 ms to list them, so its answer is kept until an address comes, goes or changes state."""
    now, signature = time.monotonic(), _signature() if sys.platform == "win32" else None
    if signature is None or signature != _listed[0] or now - _listed[1] >= 600:
        _listed[:] = signature, now, (psutil.net_if_stats(), psutil.net_if_addrs())
    return _listed[2]


def networks():
    """Every IPv4 interface that is up, loopback and link-local excluded: name, ip, broadcast, network, kind (lan, vpn or tailscale)."""
    stats, every = adapters()
    out = []
    for name, addresses in every.items():
        if name in stats and not stats[name].isup:
            continue
        for a in addresses:
            if a.family.name != "AF_INET" or not a.netmask:
                continue
            try:
                interface = ipaddress.ip_interface(f"{a.address}/{a.netmask}")
            except ValueError:
                continue
            if interface.ip.is_loopback or interface.ip.is_link_local:
                continue
            net = interface.network
            out.append({"name": name, "ip": str(interface.ip), "broadcast": str(net.broadcast_address) if net.prefixlen < 31 else None,
                        "network": str(net), "kind": kind_of(name, a.address)})
    return sorted(out, key=lambda n: ({"lan": 0, "vpn": 1, "tailscale": 2}[n["kind"]], n["name"], n["ip"]))


def interface_of(address, found=None):
    """The interface a device address is reached through, or None when no interface's network holds it."""
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:
        return None
    for n in found if found is not None else networks():
        if ip in ipaddress.ip_network(n["network"]):
            return n
    return None


def refresh_allowed(plugin, req, every=10.0):
    """Only an admin may rescan the network, and not more than once per `every` seconds for a plugin."""
    now = time.monotonic()
    if req.get("role") != "admin" or now - getattr(plugin, "_refreshed", -every) < every:
        return False
    plugin._refreshed = now
    return True
