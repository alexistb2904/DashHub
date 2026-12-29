"""Finds the devices that can be added, by what they announce on the home network."""
import asyncio
import re
import socket
import time
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlsplit

import aiohttp

from dashhub.api import read_capped
from dashhub.displays.cast import scan_targets
from dashhub.platform.interfaces import call_out, neighbours, networks

from . import denon, musiccast, roku, tizen
from .base import reachable
from .webos import trust

SECONDS = 3
MDNS = {"_androidtvremote2._tcp.local.": "androidtv", "_airplay._tcp.local.": "appletv"}
SSDP = ("roku:ecp", "urn:lge-com:service:webos-second-screen:1", "urn:samsung.com:device:RemoteControlReceiver:1",
        "urn:schemas-upnp-org:device:MediaRenderer:1", "urn:schemas-denon-com:device:ACT-Denon:1")
GROUP = ("239.255.255.250", 1900)
MAX_PAGE = 200_000
# The kinds that can be told apart by asking, the surest first. An Apple TV is only known by what it announces.
ASKED = ("roku", "tizen", "webos", "androidtv", "musiccast", "denon")
AT_ONCE = 24
# A TV on Wi-Fi can take more than a second to answer the first time.
KNOCK = 4
QUICK = aiohttp.ClientTimeout(total=KNOCK)
SETTLE = 2


async def mdns(net):
    from zeroconf.asyncio import AsyncServiceBrowser, AsyncServiceInfo, AsyncZeroconf

    zc, seen, found = None, set(), []
    try:
        zc = AsyncZeroconf(interfaces=[net["ip"]])
        browser = AsyncServiceBrowser(zc.zeroconf, list(MDNS), handlers=[lambda zeroconf, service_type, name, state_change: seen.add((service_type, name))])
        await asyncio.sleep(SECONDS)
        await browser.async_cancel()

        async def read(service, name):
            info = AsyncServiceInfo(service, name)
            if not await info.async_request(zc.zeroconf, 1000):
                return
            address = next((a for a in info.parsed_addresses() if ":" not in a), None)
            model = (info.decoded_properties or {}).get("model") or ""
            if address and (MDNS[service] != "appletv" or model.startswith("AppleTV")):
                found.append({"kind": MDNS[service], "address": address, "name": name.removesuffix("." + service), "detail": model})

        await asyncio.gather(*(read(*one) for one in seen))
    except Exception as e:
        print(f"remotes: mDNS unavailable on {net['name']}: {e!r}", flush=True)
    finally:
        if zc:
            await zc.async_close()
    return found


class Answers(asyncio.DatagramProtocol):
    def __init__(self):
        self.pages = {}

    def datagram_received(self, data, addr):
        text = data.decode("utf-8", "replace")
        location, kind = re.search(r"(?im)^location:\s*(\S+)", text), re.search(r"(?im)^st:\s*(\S+)", text)
        # A page is only read from the device that announces it.
        if location and urlsplit(location[1]).hostname == addr[0] and urlsplit(location[1]).scheme == "http":
            self.pages.setdefault((addr[0], location[1]), set()).add(kind[1] if kind else "")


def maker(services, page):
    text = page.lower()
    said = lambda tag: (re.search(rf"<{tag}>([^<]*)</{tag}>", page) or ("", ""))[1].strip()  # noqa: E731
    brand = said("manufacturer").lower()
    if "roku:ecp" in services or "roku" in brand:
        kind = "roku"
    elif "urn:lge-com:service:webos-second-screen:1" in services:
        kind = "webos"
    elif "samsung" in brand and ("remotecontrolreceiver" in text or "tv" in said("modelDescription").lower()):
        kind = "tizen"
    elif "yamaha" in brand and "x_device" in text:
        kind = "musiccast"
    elif "denon" in brand or "marantz" in brand:
        kind = "denon"
    else:
        return None
    return {"kind": kind, "name": said("friendlyName"), "detail": said("modelName")}


async def ssdp(http, net):
    loop = asyncio.get_running_loop()
    try:
        transport, answers = await loop.create_datagram_endpoint(Answers, local_addr=(net["ip"], 0), family=socket.AF_INET)
    except OSError:
        return []
    try:
        for _ in range(2):
            for service in SSDP:
                transport.sendto(f'M-SEARCH * HTTP/1.1\r\nHOST: 239.255.255.250:1900\r\nMAN: "ssdp:discover"\r\nMX: 2\r\nST: {service}\r\n\r\n'.encode(), GROUP)
            await asyncio.sleep(SECONDS / 2)
    except OSError:
        pass
    finally:
        transport.close()

    async def read(address, url, services):
        try:
            async with http.get(url, timeout=aiohttp.ClientTimeout(total=3), allow_redirects=False) as r:
                page = (await read_capped(r, MAX_PAGE)).decode("utf-8", "replace")
            roku.xml(page)
        except Exception:
            page = ""
        known = maker(services, page)
        return {**known, "address": address} if known else None

    pages = await asyncio.gather(*(read(address, url, services) for (address, url), services in answers.pages.items()))
    return [p for p in pages if p]


def boxes(net):
    """Broadlink boxes, which answer on their own protocol."""
    try:
        import broadlink
    except ImportError:
        return []
    found = []
    try:
        for d in broadlink.discover(timeout=SECONDS, local_ip_address=net["ip"], discover_ip_address=net["broadcast"] or "255.255.255.255"):
            if hasattr(d, "enter_learning"):
                found.append({"kind": "broadlink", "id": d.mac.hex(), "address": d.host[0], "mac": d.mac.hex(), "type": d.devtype, "locked": bool(d.is_locked),
                              "name": d.name or d.model or "Broadlink", "detail": d.model or "", "radio": hasattr(d, "sweep_frequency")})
    except (OSError, ValueError):
        pass
    return found


async def scan(http, nets):
    """Everything found, one entry per address and kind."""
    started = time.monotonic()
    local = [n for n in nets if n["kind"] != "tailscale"]
    parts = await asyncio.gather(*(mdns(n) for n in local), *(ssdp(http, n) for n in local), *(asyncio.to_thread(boxes, n) for n in local),
                                 return_exceptions=True)
    out = {}
    for one in (d for part in parts if isinstance(part, list) for d in part):
        known = out.setdefault((one["kind"], one["address"]), one)
        if not known["name"]:
            known["name"] = one["name"]
    # A TV that runs Android announces itself as a player too: the maker's own link says more.
    print(f"remotes: {len(out)} devices found in {time.monotonic() - started:.1f} s", flush=True)
    return list(out.values())


def reverse_name(address):
    try:
        return socket.getnameinfo((address, 0), socket.NI_NAMEREQD)[0].split(".")[0]
    except OSError:
        return ""


async def page(hub, url):
    async with hub.http.get(url, timeout=QUICK, allow_redirects=False, ssl=trust()) as r:
        return await r.content.read(200)


async def says(hub, kind, address):
    """The name of a device when it is of this kind, "" when it has none to give. Raises when it is something else."""
    if kind == "roku":
        about = await roku.about(hub, address)
        return about.get("user-device-name") or about.get("friendly-device-name") or about.get("model-name") or ""
    if kind == "tizen":
        about = (await tizen.about(hub, address))["device"]
        if not about:
            raise ValueError
        return str(about.get("name") or "")
    if kind == "musiccast":
        return str((await musiccast.ask(hub, address, "system/getDeviceInfo")).get("model_name") or "")
    if kind == "webos":
        # Many programs use these ports, but only a TV from LG greets this way on them.
        greetings = await asyncio.gather(*(page(hub, f"{scheme}://{address}:{port}/") for port, scheme in ((3001, "https"), (3000, "http"))), return_exceptions=True)
        if not any(isinstance(g, bytes) and b"Hello world" in g for g in greetings):
            raise ValueError
        return ""
    if kind == "androidtv":
        if not await reachable(address, 6466, KNOCK):
            raise ValueError
        return ""
    async with asyncio.timeout(KNOCK):
        reader, writer = await asyncio.open_connection(address, denon.PORT)
        try:
            writer.write(b"PW?\r")
            if not (await reader.readuntil(b"\r")).startswith(b"PW"):
                raise ValueError
        finally:
            writer.close()
    return ""


async def recognize(hub, address):
    """(kind, name) of the machine at this address, or (None, "")."""
    said = await asyncio.gather(*(asyncio.wait_for(says(hub, kind, address), KNOCK) for kind in ASKED), return_exceptions=True)
    return next(((kind, name) for kind, name in zip(ASKED, said) if isinstance(name, str)), (None, ""))


async def sweep(hub, found):
    """Every machine of the home network, with its kind when DashHub can control it. `found` is what scan() heard."""
    targets = scan_targets([n["ip"] for n in await asyncio.to_thread(networks)])
    await asyncio.to_thread(call_out, targets)
    await asyncio.sleep(SETTLE)
    there = sorted(set(targets) & set(await asyncio.to_thread(neighbours)) | {f["address"] for f in found}, key=lambda a: tuple(map(int, a.split("."))))
    heard = {f["address"]: (f["kind"], f["name"]) for f in found}
    gate = asyncio.Semaphore(AT_ONCE)

    async def one(address):
        if address in heard:
            return heard[address]
        async with gate:
            return await recognize(hub, address)

    # Asking for a name can take several seconds: not on the threads the rest of DashHub uses.
    pool, loop = ThreadPoolExecutor(16), asyncio.get_running_loop()
    try:
        naming = [loop.run_in_executor(pool, reverse_name, a) for a in there]
        known = await asyncio.gather(*(one(a) for a in there))
        if naming:
            await asyncio.wait(naming, timeout=1)
        names = [f.result() if f.done() else "" for f in naming]
    finally:
        pool.shutdown(wait=False, cancel_futures=True)
    return [{"address": a, "kind": kind, "name": name or other} for a, (kind, name), other in zip(there, known, names)]
