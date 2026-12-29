import asyncio
import contextlib
import ctypes
import re
import socket
import sys
import time
from urllib.parse import quote, urlsplit

import aiohttp
from aiohttp import web

from dashhub.stream_deck import keyart
from dashhub.api import Plugin, action, button, control, field, player, read_capped, slider
from dashhub.platform.interfaces import interface_of, networks, refresh_allowed

PORT = 1400
SSDP = ("239.255.255.250", 1900)
SEARCH = ('M-SEARCH * HTTP/1.1\r\nHOST: 239.255.255.250:1900\r\nMAN: "ssdp:discover"\r\nMX: 1\r\n'
          'ST: urn:schemas-upnp-org:device:ZonePlayer:1\r\n\r\n').encode()
WAIT = 1.5
TIMEOUT = aiohttp.ClientTimeout(total=3)
# SyntaxError is the ParseError of ElementTree, loaded only once a speaker answers.
BAD = (aiohttp.ClientError, asyncio.TimeoutError, OSError, ValueError, LookupError, TypeError, AttributeError, SyntaxError)
MAX_ART = 2 << 20
ART_TYPES = ("image/jpeg", "image/png", "image/webp", "image/gif")
PATHS = {"AVTransport": "/MediaRenderer/AVTransport/Control", "RenderingControl": "/MediaRenderer/RenderingControl/Control",
         "ZoneGroupTopology": "/ZoneGroupTopology/Control"}
COMMAND_CHOICES = [["play_pause", "sonos.play_or_pause"], ["next", "sonos.next"], ["previous", "sonos.previous"], ["stop", "sonos.stop"]]
DETECTED = field("detected", "sonos.detected", kind="devices", url="/p/sonos/detected")
REFRESH_CAP = 6
ROOM = field("room", "sonos.room", kind="remote", url="/p/sonos/rooms")


class SonosError(Exception):
    pass


class Collector(asyncio.DatagramProtocol):
    def __init__(self):
        self.answers = []

    def datagram_received(self, data, addr):
        self.answers.append(data)

    def error_received(self, exc):
        pass


def keep_reading_after_unreachable(sock):
    # Windows ends a UDP socket's reads when a target answers with an ICMP unreachable
    if sys.platform == "win32":
        ctypes.windll.ws2_32.WSAIoctl(sock.fileno(), 0x9800000C, ctypes.byref(ctypes.c_ulong(0)), 4, None, 0, ctypes.byref(ctypes.c_ulong()), None, None)


def search_socket(ip):
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        keep_reading_after_unreachable(sock)
        if ip:
            sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_IF, socket.inet_aton(ip))
        sock.bind((ip or "0.0.0.0", 0))
    except OSError:
        sock.close()
        raise
    return sock


def scan_targets():
    try:
        return networks() or [None]
    except Exception:
        return [None]


async def discover(nets=None):
    nets = await asyncio.to_thread(scan_targets) if nets is None else nets
    loop = asyncio.get_running_loop()
    sent = []
    try:
        for net in nets:
            try:
                sock = search_socket(net and net["ip"])
            except OSError:
                continue
            try:
                transport, collector = await loop.create_datagram_endpoint(Collector, sock=sock)
            except OSError:
                sock.close()
                continue
            sent.append((transport, collector, net))
            targets = [SSDP] + ([(net["broadcast"], SSDP[1])] if net and net.get("broadcast") else [])
            for target in targets:
                try:
                    transport.sendto(SEARCH, target)
                except OSError:
                    pass
        await asyncio.sleep(WAIT)
    finally:
        for transport, _, _ in sent:
            transport.close()
    found = {}
    for _, collector, net in sent:
        for data in collector.answers:
            if m := re.search(rb"^location:\s*(\S+)", data, re.I | re.M):
                netloc = urlsplit(m[1].decode("ascii", "replace")).netloc
                if netloc and netloc not in found:
                    found[netloc] = net["name"] if net else ""
    return list(found.items())


def local(tag):
    return tag.rsplit("}", 1)[-1]


def find(root, name):
    el = next((e for e in root.iter() if local(e.tag) == name), None)
    return (el.text or "").strip() if el is not None else ""


def seconds(text):
    parts = str(text or "").split(":")
    if len(parts) != 3 or not all(p.isdigit() for p in parts):
        return 0
    h, m, s = map(int, parts)
    return h * 3600 + m * 60 + s


def clock(total):
    total = max(int(total), 0)
    return f"{total // 3600}:{total // 60 % 60:02d}:{total % 60:02d}"


def topology(text):
    import xml.etree.ElementTree as ET

    rooms = {}
    for group in ET.fromstring(text).iter("ZoneGroup"):
        for m in group.findall("ZoneGroupMember"):
            if m.get("Invisible") == "1" or m.get("IsZoneBridge") == "1" or not m.get("UUID"):
                continue
            rooms[m.get("UUID")] = {"name": m.get("ZoneName") or m.get("UUID"), "group": group.get("Coordinator"),
                                    "address": urlsplit(m.get("Location") or "").netloc}
    return {k: r for k, r in rooms.items() if r["group"] in rooms and r["address"]}


def track(meta):
    import xml.etree.ElementTree as ET

    title = artist = album = art = ""
    if meta.startswith("<"):
        with contextlib.suppress(ET.ParseError):
            root = ET.fromstring(meta)
            title, artist, album, art = find(root, "title"), find(root, "creator"), find(root, "album"), find(root, "albumArtURI")
            stream = find(root, "streamContent")
            if " - " in stream:
                artist, title = stream.split(" - ", 1)
            elif stream:
                artist, title = title, stream
    return title, artist, album, art


class Sonos(Plugin):
    id = "sonos"
    scope = "network"
    name = "sonos.name"
    description = "sonos.description"
    icon = "sonos"
    opt_in = True
    setup_help = "sonos.setup_help"
    on_demand = True
    interval = 3
    settings = [DETECTED, field("addresses", "sonos.addresses", kind="list", help="sonos.addresses_help")]
    widgets = [
        player("sonos.player", "sonos.player", icon="speaker", fields=[ROOM], may=["sonos.command", "sonos.seek"]),
        dict(type="sonos.rooms", label="sonos.rooms", icon="speaker", w=4, h=4,
             may=["sonos.command", "sonos.set_volume", "sonos.mute", "sonos.join", "sonos.leave"], fields=[
                 field("rooms", "sonos.rooms_shown", kind="remote", url="/p/sonos/rooms", multi=True, help="sonos.rooms_shown_help"),
             ]),
    ]
    presets = [
        button("sonos.play_or_pause_sonos", "play", "sonos.command", icon_on="pause", command="play_pause", room=""),
        slider("sonos.volume", "speaker", "sonos.volume"),
    ]
    stream_deck_support = {"sonos.player": "keys", "sonos.rooms": "keys"}

    async def start(self):
        self.problem = "looking"
        self.rooms = {}
        self.groups = {}
        self.cache = {}
        self.found, self.models, self.scanning = {}, {}, False
        self.lock = asyncio.Lock()
        self._publish()

    def status(self):
        if self.problem == "ready":
            return None
        return self.t({"looking": "sonos.looking", "none": "sonos.no_speaker_found"}.get(self.problem, "sonos.isnt_answering"))

    async def _soap(self, address, service, verb, **args):
        import xml.etree.ElementTree as ET
        from xml.sax.saxutils import escape

        body = "".join(f"<{k}>{escape(str(v))}</{k}>" for k, v in args.items())
        envelope = ('<?xml version="1.0" encoding="utf-8"?><s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/" '
                    's:encodingStyle="http://schemas.xmlsoap.org/soap/encoding/"><s:Body>'
                    f'<u:{verb} xmlns:u="urn:schemas-upnp-org:service:{service}:1">{body}</u:{verb}></s:Body></s:Envelope>')
        headers = {"Content-Type": 'text/xml; charset="utf-8"', "SOAPACTION": f'"urn:schemas-upnp-org:service:{service}:1#{verb}"'}
        try:
            async with self.http.post(f"http://{address}{PATHS[service]}", data=envelope.encode(), headers=headers,
                                      timeout=TIMEOUT, allow_redirects=False) as r:
                text = await r.text()
                if r.status != 200:
                    raise SonosError(verb)
            answer = next(e for e in ET.fromstring(text).iter() if local(e.tag) == f"{verb}Response")
        except SonosError:
            raise
        except (*BAD, StopIteration) as e:
            raise SonosError(verb) from e
        return {local(child.tag): child.text or "" for child in answer}

    async def _topology(self):
        typed = [str(a).strip() for a in self.config.get("addresses") or [] if str(a).strip()]
        known = [r["address"] for r in self.rooms.values()] + [a if ":" in a else f"{a}:{PORT}" for a in typed]
        for round_ in range(2):
            for address in dict.fromkeys(known):
                try:
                    return topology((await self._soap(address, "ZoneGroupTopology", "GetZoneGroupState"))["ZoneGroupState"])
                except (SonosError, KeyError, SyntaxError):
                    continue
            if round_ == 0:
                self.found = dict(await discover())
                known = list(self.found)
        raise SonosError("none" if not known else "off")

    async def poll(self):
        async with self.lock:
            await self._poll()

    async def _poll(self):
        try:
            rooms = await self._topology()
            self.problem = "ready"
        except SonosError as e:
            self.problem = str(e)
            self.rooms, self.groups = {}, {}
            self._publish()
            return
        coordinators = list(dict.fromkeys(r["group"] for r in rooms.values()))
        found = await asyncio.gather(*(self._group(rooms[c]["address"]) for c in coordinators),
                                     *(self._volume(r["address"]) for r in rooms.values()), return_exceptions=True)
        now = round(time.time(), 1)
        groups = {}
        for coord, media in zip(coordinators, found):
            if isinstance(media, dict):
                media.update(at=now, members=[k for k, r in rooms.items() if r["group"] == coord])
                before = self.groups.get(coord)
                # keep the last position while the new one matches what the screens already compute, so nothing is resent
                if before and before.get("key") == media["key"] and before["playing"] == media["playing"]:
                    if abs(before["pos"] + (now - before["at"] if media["playing"] else 0) - media["pos"]) < 2:
                        media.update(pos=before["pos"], at=before["at"])
                groups[coord] = media
        for (uuid, room), volume in zip(rooms.items(), found[len(coordinators):]):
            room.update(volume if isinstance(volume, dict) else {"volume": None, "muted": None})
            room.update(playing=bool(groups.get(room["group"], {}).get("playing")), coordinator=uuid == room["group"])
        self.rooms, self.groups = rooms, groups
        self._publish()

    async def _group(self, address):
        state = await self._soap(address, "AVTransport", "GetTransportInfo", InstanceID=0)
        info = await self._soap(address, "AVTransport", "GetPositionInfo", InstanceID=0)
        title, artist, album, art = track(info.get("TrackMetaData") or "")
        dur = seconds(info.get("TrackDuration"))
        return {"has": bool(title), "title": title, "artist": artist, "album": album, "art": bool(art), "image": art,
                "playing": state.get("CurrentTransportState") in ("PLAYING", "TRANSITIONING"),
                "pos": seconds(info.get("RelTime")), "dur": dur, "key": f"{info.get('TrackURI', '')}|{title}"[:300],
                "can": {"seek": dur > 0}}

    async def _volume(self, address):
        volume = await self._soap(address, "RenderingControl", "GetVolume", InstanceID=0, Channel="Master")
        mute = await self._soap(address, "RenderingControl", "GetMute", InstanceID=0, Channel="Master")
        return {"volume": max(0, min(100, int(volume.get("CurrentVolume") or 0))) / 100, "muted": mute.get("CurrentMute") == "1"}

    def _publish(self):
        self.publish({"connected": self.problem == "ready", "problem": "" if self.problem == "ready" else self.problem,
                      "playing": any(g["playing"] for g in self.groups.values()), "count": len(self.rooms)})
        self.publish({k: {x: v for x, v in r.items() if x != "address"} for k, r in self.rooms.items()}, part="rooms")
        self.publish({k: {x: v for x, v in g.items() if x != "image"} for k, g in self.groups.items()}, part="groups")

    def stream_deck(self, w, wide, high):
        rooms, groups = self.host.state.get("sonos_rooms") or {}, self.host.state.get("sonos_groups") or {}
        if w.get("type") == "sonos.rooms":
            picked = [str(x.get("value") if isinstance(x, dict) else x) for x in w.get("rooms") or []]
            faces = []
            for k in sorted((k for k in picked or rooms if k in rooms), key=lambda k: rooms[k]["name"]):
                r, has = rooms[k], bool((groups.get(rooms[k]["group"]) or {}).get("has"))
                face = {"t": "icon", "icon": ("pause" if r["playing"] else "play") if has else "speaker", "foot": r["name"],
                        "do": [{"do": "sonos.command", "room": k, "command": "play_pause"}] if has else None}
                if r.get("volume") is not None:
                    level = keyart.part(r["volume"])
                    face.update(t="ring", ratio=level, off=bool(r.get("muted")),
                                slide={"at": level, "do": {"do": "sonos.set_volume", "room": k}, "key": "percent", "most": 100})
                faces.append(face)
            return {"faces": faces, "more": True} if faces else keyart.away("speaker")
        room = w["room"] if w.get("room") in rooms else next((k for k, r in rooms.items() if r["coordinator"] and r["playing"]), None) or \
            next((k for k, r in rooms.items() if r["coordinator"]), None)
        group = rooms[room]["group"] if room else ""
        m = groups.get(group) or {}
        url = f"http://127.0.0.1:{self.host.settings['port']}/p/sonos/art?group={quote(group, safe='')}&k={quote(m.get('key') or '', safe='')}" if m.get("art") else ""
        if not m.get("has"):
            return keyart.away("speaker")

        def go(command, icon):
            return {"t": "icon", "icon": icon, "do": [{"do": "sonos.command", "room": w.get("room") or "", "command": command}]}

        return keyart.player(w, wide, high, m, keyart.image(url), "speaker", go("play_pause", "pause" if m.get("playing") else "play"), go("previous", "prev"), go("next", "next"))

    def routes(self):
        return [("GET", "rooms", self._rooms_route), ("GET", "art", self._art), ("GET", "detected", self._detected)]

    async def _model(self, address):
        if address not in self.models:
            import xml.etree.ElementTree as ET

            try:
                async with self.http.get(f"http://{address}/xml/device_description.xml", timeout=TIMEOUT, allow_redirects=False) as r:
                    root = ET.fromstring(await r.text()) if r.status == 200 else None
                self.models[address] = (find(root, "modelName") if root is not None else "") or ""
            except BAD:
                return ""
        return self.models[address]

    async def _detected(self, req):
        if req.query.get("refresh") and not self.scanning and refresh_allowed(self, req):
            self.scanning = True
            try:
                async with asyncio.timeout(REFRESH_CAP):
                    self.found = dict(await discover())
                    await self.poll()
            except (TimeoutError, OSError):
                pass
            finally:
                self.scanning = False
        nets = [n for n in await asyncio.to_thread(scan_targets) if n]
        typed = [str(a).strip() for a in self.config.get("addresses") or [] if str(a).strip()]
        rows = {r["address"]: r["name"] for r in self.rooms.values()}
        online = set(rows)
        for address in list(self.found) + [a if ":" in a else f"{a}:{PORT}" for a in typed]:
            rows.setdefault(address, address.rpartition(":")[0])
        models = await asyncio.gather(*(self._model(a) for a in rows if a in online))
        models = dict(zip((a for a in rows if a in online), models))

        def via(address):
            net = interface_of(address.rpartition(":")[0], nets)
            return self.found.get(address) or (net["name"] if net else "")

        devices = [{"id": a, "label": name, "detail": models.get(a, ""), "icon": "speaker", "address": a.rpartition(":")[0],
                    "via": via(a), "online": a in online} for a, name in rows.items()]
        return web.json_response({"devices": sorted(devices, key=lambda d: (not d["online"], d["label"].lower())),
                                  "scanned": [{"name": n["name"], "ip": n["ip"], "kind": n["kind"]} for n in nets], "scanning": self.scanning})

    async def _rooms_route(self, _):
        if not self.rooms:
            await self.poll()
        return web.json_response(sorted(({"value": k, "label": r["name"], "icon": "speaker"} for k, r in self.rooms.items()),
                                        key=lambda i: i["label"]))

    async def _art(self, req):
        group = self.groups.get(req.query.get("group", ""))
        image = group and group["image"]
        if not image:
            raise web.HTTPNotFound()
        url = f"http://{self.rooms[req.query['group']]['address']}{image}" if image.startswith("/") else image
        if urlsplit(url).scheme not in ("http", "https"):
            raise web.HTTPNotFound()
        if url not in self.cache:
            try:
                async with self.http.get(url, timeout=TIMEOUT) as r:
                    kind = r.headers.get("Content-Type", "").split(";")[0].strip().lower()
                    body = await read_capped(r, MAX_ART)
                    if r.status != 200 or kind not in ART_TYPES or len(body) > MAX_ART:
                        raise web.HTTPNotFound()
            except BAD:
                raise web.HTTPNotFound() from None
            current = tuple(g["image"] for g in self.groups.values() if g["image"])
            self.cache = {u: v for u, v in self.cache.items() if u.endswith(current)}
            if len(self.cache) >= 32:
                self.cache.pop(next(iter(self.cache)))
            self.cache[url] = body, kind
        body, kind = self.cache[url]
        return web.Response(body=body, content_type=kind, headers={"Cache-Control": "private, max-age=86400"})

    def _room(self, room):
        room = str(room or "")
        if not room:
            room = next((k for k, r in self.rooms.items() if r["coordinator"] and r["playing"]), None) or \
                next((k for k, r in self.rooms.items() if r["coordinator"]), "")
        if room not in self.rooms:
            raise ValueError(self.t("sonos.pick_a_room"))
        return room, self.rooms[room]

    async def _send(self, address, service, verb, **args):
        try:
            await self._soap(address, service, verb, InstanceID=0, **args)
        except SonosError:
            raise ConnectionError(self.t("sonos.speaker_refused")) from None

    @action("command", "sonos.control_playback", icon="play", icon_on="pause", active="sonos_rooms.{room}.playing", fields=[
        field("command", "sonos.what_to_do", kind="select", default="play_pause", choices=COMMAND_CHOICES), ROOM,
    ])
    async def command(self, command="play_pause", room=""):
        _, r = self._room(room)
        coord = self.rooms[r["group"]]
        verb = {"next": "Next", "previous": "Previous", "stop": "Stop"}.get(command)
        if command == "play_pause":
            verb = "Pause" if r["playing"] else "Play"
        if not verb:
            raise ValueError(self.t("sonos.speaker_refused"))
        await self._send(coord["address"], "AVTransport", verb, **({"Speed": 1} if verb == "Play" else {}))
        if verb in ("Play", "Pause") and r["group"] in self.groups:
            self.groups[r["group"]]["playing"] = verb == "Play"
            for other in self.rooms.values():
                if other["group"] == r["group"]:
                    other["playing"] = verb == "Play"
            self._publish()
        self.refresh()

    @action("seek", "sonos.go_to_a_position", hidden=True, fields=[ROOM, field("pos", "sonos.go_to_a_position", kind="number", default=0)])
    async def seek(self, room="", pos=0):
        _, r = self._room(room)
        await self._send(self.rooms[r["group"]]["address"], "AVTransport", "Seek", Unit="REL_TIME", Target=clock(float(pos or 0)))
        self.refresh()

    @control("volume", "sonos.volume", icon="speaker", value="sonos_rooms.{room}.volume", muted="sonos_rooms.{room}.muted", tap="sonos.mute",
             fields=[ROOM])
    async def volume(self, value=0, room=""):
        _, r = self._room(room)
        level = round(max(0.0, min(1.0, float(value or 0))) * 100)
        await self._send(r["address"], "RenderingControl", "SetVolume", Channel="Master", DesiredVolume=level)
        r["volume"] = level / 100
        self._publish()

    @action("set_volume", "sonos.volume", icon="speaker", hidden=True, fields=[ROOM, field("percent", "sonos.percent", kind="number", default=30)])
    async def set_volume(self, room="", percent=30):
        await self.volume(float(percent or 0) / 100, room)

    @action("mute", "sonos.mute_a_room", icon="volume-off", active="sonos_rooms.{room}.muted", fields=[ROOM])
    async def mute(self, room=""):
        _, r = self._room(room)
        await self._send(r["address"], "RenderingControl", "SetMute", Channel="Master", DesiredMute=0 if r["muted"] else 1)
        r["muted"] = not r["muted"]
        self._publish()

    @action("join", "sonos.group_rooms", icon="group", fields=[ROOM, field("to", "sonos.play_with", kind="remote", url="/p/sonos/rooms")])
    async def join(self, room="", to=""):
        key, r = self._room(room)
        if to not in self.rooms or to == key:
            raise ValueError(self.t("sonos.pick_a_room"))
        coord = self.rooms[to]["group"]
        if r["group"] != coord:
            await self._send(r["address"], "AVTransport", "SetAVTransportURI", CurrentURI=f"x-rincon:{coord}", CurrentURIMetaData="")
        self.refresh()

    @action("leave", "sonos.ungroup_a_room", icon="speaker", fields=[ROOM])
    async def leave(self, room=""):
        key, r = self._room(room)
        if any(k != key and o["group"] == r["group"] for k, o in self.rooms.items()):
            await self._send(r["address"], "AVTransport", "BecomeCoordinatorOfStandaloneGroup")
        self.refresh()
