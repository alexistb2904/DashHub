import asyncio
import importlib.util
import json
import os
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path
from types import SimpleNamespace
from xml.sax.saxutils import escape

import aiohttp
from aiohttp import web

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "apps" / "server"))
os.environ["DASHHUB_DATA"] = tempfile.mkdtemp()
spec = importlib.util.spec_from_file_location("sonos_plugin", HERE / "plugin.py")
sonos = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sonos)
sonos.WAIT = 0.2
NET = {"name": "test0", "ip": "127.0.0.1", "broadcast": None, "network": "127.0.0.0/8", "kind": "lan"}
sonos.networks = lambda: [NET]

A, B, C, SUB = "RINCON_A0001400", "RINCON_B0001400", "RINCON_C0001400", "RINCON_D0001400"
JPEG = b"\xff\xd8sonos-art"
META = ('<DIDL-Lite xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:upnp="urn:schemas-upnp-org:metadata-1-0/upnp/" '
        'xmlns="urn:schemas-upnp-org:metadata-1-0/DIDL-Lite/"><item><dc:title>Song &amp; Dance</dc:title><dc:creator>Band</dc:creator>'
        '<upnp:album>Album</upnp:album><upnp:albumArtURI>/getaa?s=1&amp;u=x-sonos-spotify%3a1</upnp:albumArtURI></item></DIDL-Lite>')
RADIO = ('<DIDL-Lite xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:r="urn:schemas-rinconnetworks-com:metadata-1-0/">'
         '<item><dc:title>x-sonosapi-stream:s1</dc:title><r:streamContent>Artist - Live Song</r:streamContent></item></DIDL-Lite>')


class Speaker:
    def __init__(self, uuid, volume):
        self.uuid, self.volume, self.muted, self.calls = uuid, volume, False, []
        self.state, self.meta, self.rel, self.dur = "PLAYING", META, "0:01:00", "0:03:20"

    async def soap(self, req):
        verb = req.headers["SOAPACTION"].strip('"').split("#")[1]
        assert req.headers["SOAPACTION"].strip('"').split("#")[0].endswith(req.path.split("/")[-2] + ":1"), req.path
        body = ET.fromstring(await req.text())
        args = {e.tag: e.text or "" for e in next(e for e in body.iter() if e.tag.endswith(verb))}
        self.calls.append((verb, args))
        out = {
            "GetZoneGroupState": lambda: {"ZoneGroupState": self.world.topology()},
            "GetTransportInfo": lambda: {"CurrentTransportState": self.state, "CurrentTransportStatus": "OK"},
            "GetPositionInfo": lambda: {"Track": "1", "TrackDuration": self.dur, "TrackMetaData": self.meta, "TrackURI": "x-sonos-spotify:1",
                                        "RelTime": self.rel},
            "GetVolume": lambda: {"CurrentVolume": str(self.volume)},
            "GetMute": lambda: {"CurrentMute": "1" if self.muted else "0"},
        }.get(verb, lambda: {})()
        if verb == "Next" and self.state == "STOPPED":
            return web.Response(status=500, text="<s:Envelope><s:Body><s:Fault><detail><UPnPError><errorCode>701</errorCode></UPnPError></detail></s:Fault></s:Body></s:Envelope>")
        if verb == "SetVolume":
            self.volume = int(args["DesiredVolume"])
        if verb == "SetMute":
            self.muted = args["DesiredMute"] == "1"
        if verb == "SetAVTransportURI":
            self.world.groups[self.uuid] = args["CurrentURI"].split(":", 1)[1]
        if verb == "BecomeCoordinatorOfStandaloneGroup":
            self.world.groups[self.uuid] = self.uuid
        inner = "".join(f"<{k}>{escape(v)}</{k}>" for k, v in out.items())
        return web.Response(text=f'<?xml version="1.0"?><s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/"><s:Body>'
                                 f'<u:{verb}Response xmlns:u="urn:x">{inner}</u:{verb}Response></s:Body></s:Envelope>', content_type="text/xml")

    async def art(self, req):
        assert req.query["u"] == "x-sonos-spotify:1"
        self.calls.append(("art", {}))
        return web.Response(body=JPEG, content_type="image/jpeg")


class World:
    def __init__(self):
        self.speakers, self.ports = {A: Speaker(A, 30), B: Speaker(B, 20), C: Speaker(C, 50)}, {}
        self.groups = {A: A, B: A, C: C}
        self.names = {A: "Living room", B: "Kitchen", C: "Bedroom"}

    def topology(self):
        out = "<ZoneGroupState><ZoneGroups>"
        for coord in dict.fromkeys(self.groups.values()):
            out += f'<ZoneGroup Coordinator="{coord}" ID="{coord}:1">'
            for uuid, g in self.groups.items():
                if g == coord:
                    out += (f'<ZoneGroupMember UUID="{uuid}" Location="http://127.0.0.1:{self.ports[uuid]}/xml/device_description.xml" '
                            f'ZoneName="{self.names[uuid]}">')
                    if uuid == A:
                        out += f'<Satellite UUID="{SUB}" Location="http://127.0.0.1:1/x.xml" ZoneName="Living room" Invisible="1"/>'
                    out += "</ZoneGroupMember>"
            if coord == A:
                out += f'<ZoneGroupMember UUID="{SUB}" Location="http://127.0.0.1:1/x.xml" ZoneName="Living room" Invisible="1"/>'
            out += "</ZoneGroup>"
        return out + "</ZoneGroups><VanishedDevices/></ZoneGroupState>"


class Ssdp(asyncio.DatagramProtocol):
    def __init__(self, location):
        self.location, self.got = location, []

    def connection_made(self, transport):
        self.transport = transport

    def datagram_received(self, data, addr):
        self.got.append(data)
        if b"ZonePlayer" in data:
            self.transport.sendto(f"HTTP/1.1 200 OK\r\nCACHE-CONTROL: max-age = 1800\r\nLOCATION: {self.location}\r\n"
                                  "ST: urn:schemas-upnp-org:device:ZonePlayer:1\r\n\r\n".encode(), addr)


class Host:
    def __init__(self):
        self.state, self.data = {}, Path(tempfile.mkdtemp())

    def set_state(self, key, value):
        self.state[key] = value

    def kick(self, *_):
        pass


async def fails(call, words):
    try:
        await call
    except (ValueError, ConnectionError) as e:
        assert words in str(e).lower(), str(e)
        return
    raise AssertionError("did not fail")


async def main():
    assert sonos.seconds("1:02:03") == 3723 and sonos.seconds("NOT_IMPLEMENTED") == 0 and sonos.clock(3723.9) == "1:02:03"
    assert sonos.track(RADIO)[:2] == ("Live Song", "Artist") and sonos.track("NOT_IMPLEMENTED") == ("", "", "", "")

    world = World()
    runners = []
    for uuid, speaker in world.speakers.items():
        speaker.world = world
        app = web.Application()
        for path in sonos.PATHS.values():
            app.router.add_post(path, speaker.soap)
        app.router.add_get("/getaa", speaker.art)
        runner = web.AppRunner(app)
        await runner.setup()
        site = web.TCPSite(runner, "127.0.0.1", 0)
        await site.start()
        runners.append(runner)
        world.ports[uuid] = site._server.sockets[0].getsockname()[1]
    a, b, c = (world.speakers[k] for k in (A, B, C))
    c.state, c.meta, c.rel, c.dur = "PAUSED_PLAYBACK", RADIO, "0:00:00", "0:00:00"

    _, ssdp = await asyncio.get_running_loop().create_datagram_endpoint(
        lambda: Ssdp(f"http://127.0.0.1:{world.ports[B]}/xml/device_description.xml"), local_addr=("127.0.0.1", 0))
    sonos.SSDP = ssdp.transport.get_extra_info("sockname")

    host = Host()
    host.http = aiohttp.ClientSession()
    plugin = sonos.Sonos(host, HERE)
    await plugin.start()
    assert "looking" in plugin.status().lower()
    await plugin.poll()
    assert plugin.status() is None and len(ssdp.got) == 1 and b"ZonePlayer:1" in ssdp.got[0]
    rooms, groups = host.state["sonos_rooms"], host.state["sonos_groups"]
    assert host.state["sonos"] == {"connected": True, "problem": "", "playing": True, "count": 3}, host.state["sonos"]
    assert set(rooms) == {A, B, C} and SUB not in rooms
    assert rooms[A] == {"name": "Living room", "group": A, "volume": 0.3, "muted": False, "playing": True, "coordinator": True}, rooms[A]
    assert rooms[B]["group"] == A and not rooms[B]["coordinator"] and rooms[B]["playing"] and rooms[B]["volume"] == 0.2
    assert set(groups) == {A, C}
    g = groups[A]
    assert g["title"] == "Song & Dance" and g["artist"] == "Band" and g["album"] == "Album" and g["art"] and g["playing"]
    assert g["pos"] == 60 and g["dur"] == 200 and g["members"] == [A, B] and g["can"] == {"seek": True}
    assert groups[C]["title"] == "Live Song" and not groups[C]["playing"] and groups[C]["can"] == {"seek": False}
    assert "127.0.0.1" not in json.dumps(host.state) and "getaa" not in json.dumps(host.state)
    assert not any(v == "GetTransportInfo" for v, _ in b.calls)

    at = groups[A]["at"]
    await asyncio.sleep(0.2)
    a.calls.clear()
    await plugin.poll()
    assert host.state["sonos_groups"][A]["at"] == at and len(ssdp.got) == 1
    assert [v for v, _ in a.calls if v == "GetZoneGroupState"] == ["GetZoneGroupState"]

    listed = json.loads((await plugin._rooms_route(None)).body)
    assert [i["label"] for i in listed] == ["Bedroom", "Kitchen", "Living room"]
    answer = await plugin._art(SimpleNamespace(query={"group": A}))
    assert answer.body == JPEG
    await plugin._art(SimpleNamespace(query={"group": A}))
    assert [v for v, _ in a.calls].count("art") == 1
    a.meta = META.replace("s=1", "s=2")
    await plugin.poll()
    await plugin._art(SimpleNamespace(query={"group": A}))
    assert len(plugin.cache) == 1 and "s=2" in next(iter(plugin.cache)), "the earlier song's picture is released"
    for bad in (C, "nobody"):
        try:
            await plugin._art(SimpleNamespace(query={"group": bad}))
            raise AssertionError("art without a picture")
        except web.HTTPNotFound:
            pass

    for s in world.speakers.values():
        s.calls.clear()
    await plugin.command("play_pause", room=B)
    assert host.state["sonos_groups"][A]["playing"] is False and host.state["sonos_rooms"][B]["playing"] is False
    await plugin.command("next")
    await plugin.command("play_pause", room=C)
    await plugin.seek(room=B, pos=83.7)
    await plugin.volume(0.45, room=B)
    await plugin.set_volume(room=C, percent=10)
    await plugin.mute(room=A)
    assert host.state["sonos_rooms"][B]["volume"] == 0.45 and host.state["sonos_rooms"][A]["muted"] is True
    assert a.calls == [("Pause", {"InstanceID": "0"}), ("Next", {"InstanceID": "0"}),
                       ("Seek", {"InstanceID": "0", "Unit": "REL_TIME", "Target": "0:01:23"}),
                       ("SetMute", {"InstanceID": "0", "Channel": "Master", "DesiredMute": "1"})], a.calls
    assert b.calls == [("SetVolume", {"InstanceID": "0", "Channel": "Master", "DesiredVolume": "45"})], b.calls
    assert c.calls == [("Play", {"InstanceID": "0", "Speed": "1"}), ("SetVolume", {"InstanceID": "0", "Channel": "Master", "DesiredVolume": "10"})]

    await plugin.join(room=C, to=B)
    assert c.calls[-1] == ("SetAVTransportURI", {"InstanceID": "0", "CurrentURI": f"x-rincon:{A}", "CurrentURIMetaData": ""}), c.calls[-1]
    await plugin.poll()
    assert host.state["sonos_rooms"][C]["group"] == A and set(host.state["sonos_groups"]) == {A}
    assert host.state["sonos_groups"][A]["members"] == [A, B, C]
    await plugin.leave(room=B)
    assert b.calls[-1] == ("BecomeCoordinatorOfStandaloneGroup", {"InstanceID": "0"})
    await plugin.poll()
    assert host.state["sonos_rooms"][B]["coordinator"] and host.state["sonos_groups"][A]["members"] == [A, C]
    calls = len(b.calls)
    await plugin.leave(room=B)
    assert len(b.calls) == calls

    await fails(plugin.join(room=A, to=A), "pick a room")
    await fails(plugin.mute(room="RINCON_NOPE"), "pick a room")
    await fails(plugin.command("rewind", room=A), "didn't take")
    a.state = "STOPPED"
    await fails(plugin.command("next", room=A), "didn't take")

    before = len(ssdp.got)
    both = await sonos.discover([NET, {**NET, "name": "test1", "ip": "127.0.0.2"}])
    assert len(ssdp.got) == before + 2 and [a for a, _ in both] == [f"127.0.0.1:{world.ports[B]}"] and both[0][1] == "test0", both
    assert await sonos.discover([{**NET, "ip": "203.0.113.77"}]) == []

    plugin.config = {"addresses": ["10.0.0.9"]}
    before = len(ssdp.got)
    answer = json.loads((await plugin._detected(SimpleNamespace(query={}))).body)
    assert len(ssdp.got) == before and answer["scanned"] == [{"name": "test0", "ip": "127.0.0.1", "kind": "lan"}] and not answer["scanning"]
    by_label = {d["label"]: d for d in answer["devices"]}
    assert set(by_label) == {"Bedroom", "Kitchen", "Living room", "10.0.0.9"}, by_label
    assert by_label["Kitchen"]["online"] and by_label["Kitchen"]["via"] == "test0" and by_label["Kitchen"]["address"] == "127.0.0.1"
    assert not by_label["10.0.0.9"]["online"] and by_label["10.0.0.9"]["via"] == "" and answer["devices"][-1]["label"] == "10.0.0.9"
    await plugin._detected(SimpleNamespace(query={"refresh": "1"}, get={"role": "control"}.get))
    assert len(ssdp.got) == before
    answer = json.loads((await plugin._detected(SimpleNamespace(query={"refresh": "1"}, get={"role": "admin"}.get))).body)
    assert len(ssdp.got) == before + 1 and plugin.found == {f"127.0.0.1:{world.ports[B]}": "test0"} and len(answer["devices"]) == 4
    plugin.config = {}
    sent = len(ssdp.got)

    for runner in runners:
        await runner.cleanup()
    await plugin.poll()
    assert "aren't answering" in plugin.status() and host.state["sonos_rooms"] == {} and len(ssdp.got) == sent + 1
    ssdp.transport.close()
    plugin = sonos.Sonos(host, HERE)
    await plugin.start()
    await plugin.poll()
    assert "no sonos speaker" in plugin.status().lower()
    await host.http.close()


def check_deck():
    plugin = sonos.Sonos(__import__("types").SimpleNamespace(state={"sonos_rooms": {"a": {"name": "Den", "group": "a", "coordinator": True, "playing": True, "volume": 0.3, "muted": False}},
                                                      "sonos_groups": {"a": {"has": True, "title": "Song", "playing": True, "art": True, "key": "k"}}}, settings={"port": 1}), HERE)
    key = plugin.stream_deck({"type": "sonos.player"}, 1, 1)["faces"][0]
    assert key["double"][0]["command"] == "next" and key["hold"][0]["command"] == "previous" and key["over"] == "pause"
    rooms = plugin.stream_deck({"type": "sonos.rooms"}, 2, 1)
    assert rooms["more"] and rooms["faces"][0]["slide"]["do"] == {"do": "sonos.set_volume", "room": "a"} and rooms["faces"][0]["do"][0]["command"] == "play_pause"

check_deck()
asyncio.run(main())
print("sonos: ok")
