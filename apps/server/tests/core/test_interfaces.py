from types import SimpleNamespace
from unittest import mock

import sys
from pathlib import Path

SERVER = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(SERVER))

from dashhub.platform import interfaces

AF_INET, AF_INET6 = SimpleNamespace(name="AF_INET"), SimpleNamespace(name="AF_INET6")


def addr(ip, mask, family=AF_INET):
    return SimpleNamespace(family=family, address=ip, netmask=mask)


ADDRESSES = {
    "Ethernet": [addr("192.168.1.20", "255.255.255.0"), addr("fe80::1", "ffff::", AF_INET6)],
    "Tailscale": [addr("100.94.95.26", "255.255.255.255")],
    "Wi-Fi": [addr("10.0.0.5", "255.255.0.0")],
    "ProtonVPN": [addr("10.2.0.2", "255.255.255.0")],
    "Loopback": [addr("127.0.0.1", "255.0.0.0")],
    "Auto": [addr("169.254.3.3", "255.255.0.0")],
    "Down": [addr("192.168.9.9", "255.255.255.0")],
}
STATS = {name: SimpleNamespace(isup=name != "Down") for name in ADDRESSES}

with mock.patch.object(interfaces.psutil, "net_if_addrs", return_value=ADDRESSES), mock.patch.object(interfaces.psutil, "net_if_stats", return_value=STATS):
    found = interfaces.networks()
    assert [(n["name"], n["kind"]) for n in found] == [("Ethernet", "lan"), ("Wi-Fi", "lan"), ("ProtonVPN", "vpn"), ("Tailscale", "tailscale")], found
    assert found[0]["broadcast"] == "192.168.1.255" and found[1]["broadcast"] == "10.0.255.255"
    assert found[3]["broadcast"] is None and found[3]["ip"] == "100.94.95.26"
    assert interfaces.interface_of("192.168.1.77", found)["name"] == "Ethernet"
    assert interfaces.interface_of("10.0.4.4", found)["name"] == "Wi-Fi"
    assert interfaces.interface_of("8.8.8.8", found) is None and interfaces.interface_of("nope", found) is None

ARP = {
    "win32": b"Interface: 192.168.1.20 --- 0x5\r\n  Internet Address      Physical Address      Type\r\n  192.168.1.7           a0-b1-c2-d3-e4-f5     dynamic\r\n"
             b"  192.168.1.255         ff-ff-ff-ff-ff-ff     static\r\n",
    "darwin": b"? (192.168.1.7) at a0:b1:c2:d3:e4:f5 on en0 ifscope [ethernet]\n? (192.168.1.8) at (incomplete) on en0 ifscope [ethernet]\n? (192.168.1.9) at 0:1:2:3:4:5 on en0\n",
}
for system, output in ARP.items():
    with mock.patch.object(interfaces.sys, "platform", system), mock.patch.object(interfaces.subprocess, "CREATE_NO_WINDOW", 0, create=True), \
            mock.patch.object(interfaces.subprocess, "run", return_value=SimpleNamespace(stdout=output)):
        met = interfaces.neighbours()
        assert met["192.168.1.7"] == "a0:b1:c2:d3:e4:f5" and len(met) == (1 if system == "win32" else 2), met
        assert system == "win32" or met["192.168.1.9"] == "00:01:02:03:04:05"
with mock.patch.object(interfaces.sys, "platform", "linux"), mock.patch.object(interfaces, "open", mock.mock_open(
        read_data="IP address  HW type  Flags  HW address  Mask  Device\n192.168.1.7 0x1 0x2 a0:b1:c2:d3:e4:f5 * eth0\n192.168.1.8 0x1 0x0 00:00:00:00:00:00 * eth0\n"), create=True):
    assert interfaces.neighbours() == {"192.168.1.7": "a0:b1:c2:d3:e4:f5"}


class Plug:
    pass


plug = Plug()
assert not interfaces.refresh_allowed(plug, {"role": "control"}) and not interfaces.refresh_allowed(plug, {})
assert interfaces.refresh_allowed(plug, {"role": "admin"})
assert not interfaces.refresh_allowed(plug, {"role": "admin"})
assert interfaces.refresh_allowed(plug, {"role": "admin"}, every=0)
print("interfaces: ok")
