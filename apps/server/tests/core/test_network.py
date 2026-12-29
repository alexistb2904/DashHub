import asyncio
import ipaddress

from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer

import sys
from pathlib import Path

SERVER = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(SERVER))

from dashhub.core import paths
from dashhub.routes.base import guard
from dashhub.routes.preferences import _keepers, follow_addresses

UP = {"wlan0": ["192.168.1.10"], "eth0": ["10.0.0.5"], "tailscale0": ["100.101.102.103"], "wg0": ["10.8.0.2"]}
# Which of this PC's addresses the system would leave from, per destination network.
ROUTES = {"192.168.1.0/24": "192.168.1.10", "10.0.0.0/24": "10.0.0.5", "100.64.0.0/10": "100.101.102.103", "10.8.0.0/24": "10.8.0.2"}


def route(peer):
    return next((ip for net, ip in ROUTES.items() if ipaddress.ip_address(peer) in ipaddress.ip_network(net)), "192.168.1.10")


paths.local_ip = route


def settings(choice="auto", interfaces=(), hub="192.168.1.20", up=UP):
    out = {"pc_ip": choice, "_pc_choice": choice, "interfaces": list(interfaces), "hub_ip": hub, "port": 4000}
    out.update(paths.locate(out, up))
    return out


auto = settings()
assert auto["pc_ip"] == "192.168.1.10" and auto["_addresses"] == [] and auto["hub_url"] == "http://192.168.1.10:4000/"
assert paths.address_for(auto, "100.90.1.1") == "100.101.102.103", "a Tailscale device gets the Tailscale address"
assert paths.address_for(auto, "10.8.0.9") == "10.8.0.2", "a WireGuard device gets the WireGuard address"
assert paths.address_for(auto, "chromecast.local") == paths.address_for(auto, "fe80::1") == "192.168.1.10"
assert paths.hub_url(auto, "10.0.0.7") == "http://10.0.0.5:4000/" and paths.hub_url(auto) == auto["hub_url"]

picked = settings(interfaces=["tailscale0", "wlan0"])
assert picked["pc_ip"] == "192.168.1.10", "the hub's route stays preferred when it is chosen"
assert picked["_addresses"] == ["100.101.102.103", "192.168.1.10"]
assert paths.address_for(picked, "100.90.1.1") == "100.101.102.103"
assert paths.address_for(picked, "10.0.0.7") == "192.168.1.10", "an interface left out is never given out"

remote = settings(interfaces=["tailscale0"])
assert remote["pc_ip"] == "100.101.102.103" and paths.address_for(remote, "192.168.1.30") == "100.101.102.103"

gone = settings(interfaces=["wg0"], up={k: v for k, v in UP.items() if k != "wg0"})
assert gone["_addresses"] == [] and gone["pc_ip"] == "192.168.1.10", "a disconnected interface falls back to automatic"

fixed = settings("10.0.0.5")
assert fixed["pc_ip"] == "10.0.0.5" and paths.address_for(fixed, "100.90.1.1") == "10.0.0.5", "an older fixed address still wins"

bridge = settings("100.85.97.82, 192.168.1.200,", up={"eth0": ["10.0.13.3"]})
assert bridge["pc_ip"] == "100.85.97.82" and bridge["_addresses"] == ["100.85.97.82", "192.168.1.200"]
assert paths.address_for(bridge, "192.168.1.130") == "192.168.1.200", "a TV at home gets the host's home address"
assert paths.address_for(bridge, "100.90.1.1") == "100.85.97.82", "a Tailscale device gets the Tailscale address"
assert paths.address_for(settings("100.85.97.82", up={"eth0": ["10.0.13.3"]}), "192.168.1.130") == "100.85.97.82"

from dashhub.displays.cast import scan_targets
lan = scan_targets(["192.168.1.200", "100.85.97.82", "10.0.13.3x"])
assert len(lan) == 253 and "192.168.1.200" not in lan and lan[0] == "192.168.1.1", "only the home /24, Tailscale left out"
assert scan_targets(["8.8.8.8", "127.0.0.1"]) == []

assert paths.offered(auto) == ["192.168.1.10"] and paths.offered(picked) == ["192.168.1.10", "100.101.102.103"]
assert paths.page_url(picked, "100.101.102.103", "127.0.0.1") == "http://100.101.102.103:4000/"
assert paths.page_url(picked, None, "100.101.102.103") == "http://100.101.102.103:4000/", "the editor's own address"
assert paths.page_url(picked, "8.8.8.8", "localhost") == "http://192.168.1.10:4000/", "only an address this PC gives out"

real = paths.up_addresses()
assert all(not ip.startswith(("127.", "169.254.")) for ips in real.values() for ip in ips)
assert set(paths.locate({"pc_ip": "auto", "interfaces": [], "hub_ip": "", "port": 1}, real)["_local"]) == {ip for ips in real.values() for ip in ips}


async def live():
    state = settings(interfaces=["wlan0", "wg0"], up={"wlan0": UP["wlan0"]})
    state["casts"] = [{"ip": "10.8.0.40", "show": ""}, {"ip": "192.168.1.20", "show": ""}]
    app = web.Application(middlewares=[guard(state)])
    app.router.add_get("/ok", lambda req: web.Response(text="ok"))
    app.update(settings=state, shown={}, casts={}, managed=False)
    assert [k.hub_url for k in _keepers(app).values()] == ["http://192.168.1.10:4000/", "http://192.168.1.10:4000/"]
    client = TestClient(TestServer(app, host="127.0.0.1"))
    await client.start_server()
    try:
        assert (await client.get("/ok", headers={"Host": "10.8.0.2:4000"})).status == 403
        paths.up_addresses = lambda: {"wlan0": UP["wlan0"], "wg0": UP["wg0"]}
        await follow_addresses(app)
        assert state["_addresses"] == ["192.168.1.10", "10.8.0.2"]
        assert [k.hub_url for k in app["casts"].values()] == ["http://10.8.0.2:4000/", "http://192.168.1.10:4000/"]
        assert (await client.get("/ok", headers={"Host": "10.8.0.2:4000"})).status == 200
        assert (await client.get("/ok", headers={"Host": "evil.example:4000"})).status == 403
    finally:
        for keeper in app["casts"].values():
            keeper.stop()
        await client.close()


def gateway():
    import os
    import tempfile
    from unittest import mock
    from dashhub.routes.base import container_gateway
    route = os.path.join(tempfile.mkdtemp(), "route")
    with open(route, "w", encoding="ascii") as f:
        f.write("Iface\tDestination\tGateway \tFlags\tRefCnt\tUse\tMetric\tMask\n"
                "eth0\t000D000A\t00000000\t0001\t0\t0\t0\t00FFFFFF\neth0\t00000000\t010D000A\t0003\t0\t0\t0\t00000000\n")
    assert container_gateway(route) is None, "outside a container no address stands for the others"
    with mock.patch("os.path.exists", lambda path: path == "/.dockerenv"):
        assert container_gateway(route) == "10.0.13.1"
        assert container_gateway(route + ".missing") is None
    from dashhub.routes import base
    base.shared_address.cache_clear()
    with mock.patch.object(base, "container_gateway", lambda: "10.0.13.1"):
        state = {"casts": [], "clients": [], "others": "control"}
        assert base.access(state, "10.0.13.1") == "none" and base.access(state, "10.0.13.7") == "control"
        state["clients"] = [{"ip": "10.0.13.1", "can": "view"}]
        assert base.access(state, "10.0.13.1") == "view"
    base.shared_address.cache_clear()


gateway()
asyncio.run(live())
print("network: ok")
