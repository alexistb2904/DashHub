"""Every adapter against a simulated device on this machine. No real TV or amplifier is involved."""
import asyncio
import base64
import importlib
import importlib.util
import json
import os
import sys
import tempfile
from pathlib import Path

import aiohttp
from aiohttp import web

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "apps" / "server"))
os.environ["DASHHUB_DATA"] = tempfile.mkdtemp()
spec = importlib.util.spec_from_file_location("dashhub_ext_remotes", HERE / "plugin.py", submodule_search_locations=[str(HERE)])
remotes = importlib.util.module_from_spec(spec)
sys.modules["dashhub_ext_remotes"] = remotes
spec.loader.exec_module(remotes)
part = lambda name: importlib.import_module(f"dashhub_ext_remotes.{name}")  # noqa: E731
base, webos, tizen, androidtv, roku, denon, musiccast, cec, infrared, discover = map(part, (
    "base", "webos", "tizen", "androidtv", "roku", "denon", "musiccast", "cec", "infrared", "discover"))
SECRET = "webos-client-key-0123456789"


class Host:
    def __init__(self):
        self.state, self.data, self.http, self.phones, self.deck = {}, Path(tempfile.mkdtemp()), aiohttp.ClientSession(), None, {}

    def set_state(self, key, value):
        self.state[key] = value

    def kick(self, *_):
        pass


class Hub:
    """What an adapter needs of the extension."""

    def __init__(self, http):
        self.http, self.saved = http, 0

    def t(self, key, **values):
        return key

    def code_field(self):
        return {"key": "code"}

    def changed(self):
        pass

    def save(self):
        self.saved += 1


async def until(check, what, seconds=8):
    for _ in range(int(seconds / 0.02)):
        if check():
            return
        await asyncio.sleep(0.02)
    raise AssertionError(f"never happened: {what}")


async def refused(call, *words):
    try:
        await call
    except (OSError, RuntimeError, ValueError, LookupError) as e:
        assert not words or any(w in str(e) for w in words), e
        return str(e)
    raise AssertionError("should have been refused")


async def serve(*routes, port=0):
    app = web.Application()
    app.add_routes(routes)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", port)
    await site.start()
    return runner, site._server.sockets[0].getsockname()[1]


async def test_webos(http):
    seen, buttons, allow = [], [], {"say": "registered"}

    async def pointer(req):
        ws = web.WebSocketResponse()
        await ws.prepare(req)
        async for m in ws:
            buttons.append(m.data)
        return ws

    async def tv(req):
        ws = web.WebSocketResponse()
        await ws.prepare(req)
        async for m in ws:
            said = json.loads(m.data)
            if said["type"] == "register":
                if said["payload"].get("client-key") != SECRET:
                    await ws.send_json({"type": "response", "id": said["id"], "payload": {"pairingType": "PROMPT"}})
                    if allow["say"] != "registered":
                        await ws.send_json({"type": "error", "id": said["id"], "error": "403 cancelled"})
                        continue
                await ws.send_json({"type": "registered", "id": said["id"], "payload": {"client-key": SECRET}})
                continue
            uri = said["uri"].removeprefix("ssap://")
            seen.append((uri, said["payload"]))
            answer = {"audio/getVolume": {"volumeStatus": {"volume": 24, "muteStatus": False}},
                      "com.webos.service.tvpower/power/getPowerState": {"state": "Active"},
                      "com.webos.applicationManager/getForegroundAppInfo": {"appId": "com.webos.app.hdmi1"},
                      "tv/getExternalInputList": {"devices": [{"id": "HDMI_1", "label": "Console", "appId": "com.webos.app.hdmi1"}]},
                      "com.webos.applicationManager/listLaunchPoints": {"launchPoints": [{"id": "netflix", "title": "Netflix"}, {"id": "com.webos.app.hdmi1", "title": "HDMI"}]},
                      "com.webos.service.networkinput/getPointerInputSocket": {"socketPath": f"ws://127.0.0.1:{port}/pointer"}}.get(uri)
            if uri == "com.webos.service.connectionmanager/getinfo":
                await ws.send_json({"type": "error", "id": said["id"], "error": "404 no such service"})
            else:
                await ws.send_json({"type": "response", "id": said["id"], "payload": {"returnValue": True, **(answer or {})}})
        return ws

    runner, port = await serve(web.get("/", tv), web.get("/pointer", pointer))
    webos.PORTS = ((port, "ws"),)
    hub = Hub(http)

    class Flow:
        said = []

        def tell(self, title, text=""):
            self.said.append(text)

    device = {"id": "a", "name": "TV", "address": "127.0.0.1", "kind": "webos"}
    allow["say"] = "no"
    await refused(webos.pair(hub, Flow(), dict(device)), "pair_refused")
    allow["say"] = "registered"
    await webos.pair(hub, Flow(), device)
    assert device["key"] == SECRET and "remotes.accept_on_screen" in Flow.said
    a = webos.WebOS(device, hub)
    task = asyncio.create_task(a.run())
    await until(lambda: a.apps and a.state["source"], "the TV answers")
    assert a.state["volume"] == 0.24 and a.state["muted"] is False and a.state["power"] is True
    assert a.sources[0]["name"] == "Console" and a.state["source"] == "HDMI_1" and [x["id"] for x in a.apps] == ["netflix"]
    assert "on" not in a.can and {"volume", "off", "sources", "apps"} <= set(a.can), "without its address it cannot be woken"
    await a.press("up")
    await until(lambda: buttons, "a button arrives")
    assert buttons == ["type:button\nname:UP\n\n"]
    await a.set_volume(0.5)
    await a.open_app("netflix")
    await a.set_source("HDMI_1")
    assert ("audio/setVolume", {"volume": 50}) in seen and ("system.launcher/launch", {"id": "netflix"}) in seen and ("tv/switchInput", {"inputId": "HDMI_1"}) in seen
    # The TV goes away: nothing it said is kept, and pressing says so.
    await runner.cleanup()
    await until(lambda: not a.state["online"], "the link is lost")
    assert a.state == a.blank() and a.problem == "off"
    await refused(a.press("up"), "not_answering")
    await refused(a.turn(True), "no_wake")
    task.cancel()
    # A key the TV forgot asks to pair again instead of prompting on its screen for ever.
    runner, port = await serve(web.get("/", tv))
    webos.PORTS = ((port, "ws"),)
    b = webos.WebOS({**device, "key": "old"}, hub)
    task = asyncio.create_task(b.run())
    await until(lambda: b.problem == "pair", "it asks to pair again")
    task.cancel()
    await runner.cleanup()


async def test_tizen(http):
    got, power = [], {"state": "on"}

    async def tv(req):
        ws = web.WebSocketResponse()
        await ws.prepare(req)
        await ws.send_json({"event": "ms.channel.connect", "data": {"token": "87654321"}})
        async for m in ws:
            said = json.loads(m.data)
            got.append(said)
            if said["params"].get("event") == "ed.installedApp.get":
                await ws.send_json({"event": "ed.installedApp.get", "data": {"data": [{"appId": "111", "name": "YouTube"}]}})
        return ws

    runner, port = await serve(web.get("/api/v2/channels/samsung.remote.control", tv))

    async def about(hub, address):
        return {"device": {"PowerState": power["state"], "wifiMac": "a0:b1:c2:d3:e4:f5"}}

    async def dial(hub, address, token=None):
        got.append(token)
        return await hub.http.ws_connect(f"ws://127.0.0.1:{port}/api/v2/channels/samsung.remote.control")

    tizen.about, tizen.dial = about, dial
    hub = Hub(http)
    device = {"id": "a", "name": "TV", "address": "127.0.0.1", "kind": "tizen", "token": "12345678"}
    a = tizen.Tizen(device, hub)

    async def silent(*args, **kwargs):
        raise ConnectionError

    a._upnp = silent
    task = asyncio.create_task(a.run())
    await until(lambda: a.apps, "the TV lists its apps")
    assert device["token"] == "87654321" and device["mac"] == "a0:b1:c2:d3:e4:f5" and got[0] == "12345678" and hub.saved
    assert a.state["power"] is True and a.state["volume"] is None and "volume" not in a.can, "a TV that does not give its volume offers no level"
    await a.press("volume_up")
    await until(lambda: got[-1].get("params", {}).get("DataOfCmd") == "KEY_VOLUP", "the key arrives")
    task.cancel()
    await asyncio.gather(task, return_exceptions=True)
    # In standby the TV is left alone, and shown as off rather than as away.
    power["state"], got[:] = "standby", []
    a = tizen.Tizen(device, hub)
    task = asyncio.create_task(a.run())
    await until(lambda: a.state["online"], "standby is told apart from away")
    assert a.state["power"] is False and not got and "on" in a.can
    task.cancel()
    await runner.cleanup()


async def test_roku(http):
    posts, tv = [], {"is-tv": "true", "limited": False}

    async def query(req):
        what = req.match_info["what"]
        if tv["limited"] and what != "device-info":
            raise web.HTTPForbidden()
        return web.Response(text={
            "device-info": f"<device-info><is-tv>{tv['is-tv']}</is-tv><power-mode>PowerOn</power-mode></device-info>",
            "apps": '<apps><app id="12">Netflix</app><app id="tvinput.hdmi1">Xbox</app></apps>',
            "active-app": '<active-app><app id="tvinput.hdmi1">Xbox</app></active-app>', "media-player": '<player state="play"/>'}[what])

    async def post(req):
        posts.append(req.match_info["path"])
        return web.Response()

    try:
        runner, _ = await serve(web.get("/query/{what}", query), web.post("/{path:.*}", post), port=8060)
    except OSError:
        print("test_roku skipped: port 8060 is taken")
        return
    a = roku.Roku({"id": "a", "name": "R", "address": "127.0.0.1", "kind": "roku"}, Hub(http))
    await a.poll()
    assert a.state["power"] is True and a.state["source"] == "tvinput.hdmi1" and a.state["playing"] is True and a.state["volume"] is None
    assert [s["name"] for s in a.sources] == ["Xbox"] and "volume_up" in a.keys and "volume" not in a.can
    await a.press("ok")
    await a.type("a é")
    await a.set_source("tvinput.hdmi1")
    assert posts == ["keypress/Select", "keypress/Lit_a", "keypress/Lit_ ", "keypress/Lit_é", "launch/tvinput.hdmi1"], posts
    await refused(a.set_source("../keypress/Home"))
    tv.update({"is-tv": "false", "limited": True})
    b = roku.Roku({"id": "b", "name": "R", "address": "127.0.0.1", "kind": "roku"}, Hub(http))
    await b.poll()
    assert b.problem == "limited" and b.state["power"] is None and "volume_up" not in b.keys, "a stick has no speaker"
    await runner.cleanup()
    await b.poll()
    assert not b.state["online"]


async def test_denon():
    got = []

    async def amp(reader, writer):
        writer.write(b"PWON\rMVMAX 80\rMV405\rMUOFF\rSISAT/CBL\rSSFUNSAT/CBL Cable box\rSSFUN END\rSSSODPHONO DEL\r")
        while True:
            try:
                got.append((await reader.readuntil(b"\r")).decode().strip())
            except (asyncio.IncompleteReadError, OSError):
                return writer.close()
            if got[-1] == "MUON":
                writer.write(b"MUON\r")
            if got[-1] == "PWSTANDBY":
                writer.write(b"PWSTANDBY\r")

    server = await asyncio.start_server(amp, "127.0.0.1", 0)
    denon.PORT = server.sockets[0].getsockname()[1]
    a = denon.Denon({"id": "a", "name": "Amp", "address": "127.0.0.1", "kind": "denon"}, Hub(None))
    task = asyncio.create_task(a.run())
    await until(lambda: "PHONO" in a.gone, "the amplifier answers")
    assert a.state["volume"] == round(40.5 / 80, 3) and a.state["source"] == "SAT/CBL" and a.state["power"] is True
    assert {"id": "SAT/CBL", "name": "Cable box"} in a.sources and "PHONO" not in {s["id"] for s in a.sources}
    await a.set_volume(0.25)
    await a.press("mute")
    await a.set_source("BD")
    await until(lambda: a.state["muted"] is True and "SIBD" in got, "the amplifier obeys")
    assert "MV20" in got
    await a.set_volume(40.5 / 80)
    await until(lambda: "MV405" in got, "half steps")
    await refused(a.set_source("BD\rPWSTANDBY"))
    await a.turn(False)
    await until(lambda: a.state["power"] is False, "standby is confirmed by the amplifier")
    task.cancel()
    await asyncio.gather(task, return_exceptions=True)
    server.close()


async def test_musiccast(http):
    asked = []

    async def fake(hub, address, path):
        asked.append(path)
        return {"system/getFeatures": {"zone": [{"id": "main", "func_list": ["power", "volume", "mute"], "input_list": ["hdmi1", "spotify"]}]},
                "system/getNameText": {"input_list": [{"id": "hdmi1", "text": "Apple TV"}]},
                "main/getStatus": {"power": "on", "volume": 80, "max_volume": 160, "mute": False, "input": "hdmi1"},
                "netusb/getPlayInfo": {"input": "spotify", "playback": "play"}}.get(path, {})

    musiccast.ask = fake
    a = musiccast.MusicCast({"id": "a", "name": "Y", "address": "127.0.0.1", "kind": "musiccast"}, Hub(http))
    await refused(a.set_volume(0.5))
    assert not asked, "how loud half is, is not known yet"
    await a.poll()
    assert a.state["volume"] == 0.5 and a.state["playing"] is None, "what another input plays is not what is heard"
    assert a.sources[0]["name"] == "Apple TV" and "up" not in a.keys and "mute" in a.keys
    await a.set_volume(1)
    await a.press("mute")
    assert asked[-2:] == ["main/setVolume?volume=160", "main/setMute?enable=true"]


async def test_cec():
    folder = Path(tempfile.mkdtemp())
    log = folder / "log.txt"
    fake = folder / "fake_cec.py"
    fake.write_text(f"import sys\nprint('waiting for input', flush=True)\nfor line in sys.stdin:\n    open({str(log)!r}, 'a').write(line)\n"
                    "    if line.startswith('pow'): print('power status: standby', flush=True)\n", "utf-8")
    real = asyncio.create_subprocess_exec
    cec.program = lambda: "cec-client"

    async def spawn(path, *args, **kwargs):
        return await real(sys.executable, str(fake), **kwargs)

    cec.asyncio.create_subprocess_exec = spawn
    try:
        a = cec.Cec({"id": "a", "name": "TV", "address": "", "kind": "cec"}, Hub(None))
        task = asyncio.create_task(a.run())
        await until(lambda: a.state["power"] is False, "the TV says it is in standby", 20)
        await a.turn(True)
        await a.press("up")
        await a.set_source("2")
        await refused(a.set_source("9"))
        await until(lambda: log.exists() and "tx 4F:82:20:00" in log.read_text(), "the commands arrive")
        assert "on 0" in log.read_text() and "tx 40:44:01" in log.read_text() and "tx 40:45" in log.read_text()
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
    finally:
        cec.asyncio.create_subprocess_exec = real


def test_infrared_codes():
    # The power code of a Samsung TV is E0E040BF, sent high bit first.
    def value(code):
        p = code["pulses"][2:66]
        return int("".join("1" if p[i + 1] > 1000 else "0" for i in range(0, 64, 2)), 2)

    assert f"{value(infrared.BRANDS['samsung'][1]()['power']):08X}" == "E0E040BF"
    assert f"{value(infrared.BRANDS['lg'][1]()['power']):08X}" == "20DF10EF"
    assert f"{value(infrared.BRANDS['toshiba'][1]()['mute']):08X}" == "02FD08F7"
    sony = infrared.BRANDS["sony"][1]()["power"]["pulses"]
    # Sony's power is A90: one burst of 2400, then twelve bits told by the length of the mark.
    assert f"{int(''.join('1' if p > 900 else '0' for p in sony[2:26:2]), 2):X}" == "A90" and len(sony) == 78
    packet = infrared.to_packet(infrared.nec(4, 8))
    freq, pulses = infrared.to_pulses({"b64": base64.b64encode(packet).decode()})
    assert freq == 38000 and len(pulses) == 68 and all(abs(a - b) < 40 for a, b in zip(pulses, infrared.nec(4, 8)["pulses"]))
    assert infrared.to_pulses({"b64": base64.b64encode(b"\xb2\x00\x04\x00\x01\x02\x03\x04").decode()}) is None, "a phone has no radio"
    pronto = "0000 006D 0002 0000 0157 00AC 0015 0689"
    code = infrared.read_codes(pronto)[None]
    assert 37900 < code["freq"] < 38100 and len(code["pulses"]) == 4 and 8900 < code["pulses"][0] < 9100
    found = infrared.read_codes("Filetype: IR signals file\nVersion: 1\n# \nname: Power\ntype: parsed\nprotocol: Samsung32\naddress: 07 00 00 00\ncommand: 02 00 00 00\n# \n"
                                "name: Vol_up\ntype: raw\nfrequency: 38000\nduty_cycle: 0.33\ndata: 9000 4500 560 560\n# \nname: Odd\ntype: parsed\nprotocol: Pioneer\naddress: 01\ncommand: 02\n")
    assert set(found) == {"power", "volume_up"} and value(found["power"]) == 0xE0E040BF
    for junk in ("", "hello", "name: x\ntype: raw\ndata: 1 -5\n", "0100 006D 0001 0000 0001 0001", "$(reboot)"):
        try:
            infrared.read_codes(junk)
        except ValueError:
            continue
        raise AssertionError(f"accepted {junk!r}")


def test_who_is_it():
    page = "<root><device><manufacturer>{}</manufacturer><friendlyName>Salon</friendlyName><modelName>X</modelName>{}</device></root>"
    say = lambda *a: (discover.maker(*a) or {}).get("kind")  # noqa: E731
    assert say({"roku:ecp"}, "") == "roku" and say({"urn:lge-com:service:webos-second-screen:1"}, page.format("LG", "")) == "webos"
    assert say(set(), page.format("Yamaha Corporation", "<yamaha:X_device/>")) == "musiccast" and say(set(), page.format("Denon", "")) == "denon"
    assert say(set(), page.format("Sonos, Inc.", "")) is None
    answers = discover.Answers()
    answers.datagram_received(b"HTTP/1.1 200 OK\r\nLOCATION: http://10.0.0.9/admin\r\nST: roku:ecp\r\n\r\n", ("192.168.1.5", 1900))
    assert not answers.pages, "a device cannot point DashHub at another one"
    try:
        roku.xml('<!DOCTYPE x [<!ENTITY a "b">]><x>&a;</x>')
        raise AssertionError
    except ValueError:
        pass


class Req(dict):
    def __init__(self, body=None, role="admin", **query):
        super().__init__(role=role)
        self.body, self.query, self.content_length = body, query, 10

    async def json(self):
        return self.body


async def answered(p, body):
    """What the editor ends up showing: it asks again while the extension works."""
    out = json.loads((await p.manager.post(Req(body))).text)
    for _ in range(200):
        if not out["step"] or not out["step"].get("busy"):
            return out
        await asyncio.sleep(0.02)
        out = json.loads((await p.manage_get(Req(step="1"))).text)
    raise AssertionError(f"still busy: {out['step']}")


async def test_sweep():
    """The search that looks at every machine, says what each one is and fills in the dialog."""
    asked = []
    names = ("scan", "scan_targets", "call_out", "neighbours", "reverse_name", "says")
    real = {n: getattr(discover, n) for n in names}

    async def says(hub, kind, address):
        asked.append((kind, address))
        if (kind, address) == ("tizen", "192.168.1.20"):
            return "Living room"
        if (kind, address) == ("androidtv", "192.168.1.30"):
            return ""
        raise ValueError

    discover.scan_targets = lambda addresses: [f"192.168.1.{n}" for n in (9, 20, 30, 40, 50)]
    discover.call_out = lambda addresses: None
    discover.neighbours = lambda: {f"192.168.1.{n}": "aa" for n in (20, 30, 40, 50)} | {"224.0.0.22": "bb"}
    discover.reverse_name = lambda address: {"192.168.1.30": "shield", "192.168.1.40": "printer"}.get(address, "")
    async def heard(*_):
        return [{"kind": "webos", "address": "192.168.1.9", "name": "Bedroom", "detail": ""}]

    discover.scan = heard
    discover.says, settle, discover.SETTLE = says, discover.SETTLE, 0
    host = Host()
    p = remotes.Remotes(host, HERE)
    try:
        await p.start()
        ask = lambda role="admin", **q: p.addresses_route(Req(role=role, **q))  # noqa: E731
        assert json.loads((await ask("control")).text) == [] and not asked, "only an admin searches"
        rows = json.loads((await ask()).text)
        assert [(r["value"], r["label"], r.get("sets")) for r in rows] == [
            ("192.168.1.9", "Bedroom", {"kind": "webos", "name": "Bedroom"}), ("192.168.1.20", "Living room", {"kind": "tizen", "name": "Living room"}),
            ("192.168.1.30", "shield", {"kind": "androidtv", "name": "shield"}), ("192.168.1.40", "printer", None), ("192.168.1.50", "192.168.1.50", None)], rows
        assert "192.168.1.9" not in {a for _, a in asked}, "what announced itself is not asked again"
        tried = len(asked)
        await asyncio.gather(ask(), ask())
        assert len(asked) == tried, "what was just found is told again without a new search"
        await ask(again="1")
        assert len(asked) == tried * 2
        p.saved.append({"id": "x", "kind": "tizen", "address": "192.168.1.20", "name": "TV"})
        assert "192.168.1.20" not in {r["value"] for r in json.loads((await ask()).text)}, "a device that is already added is left out"
    finally:
        for name, value in real.items():
            setattr(discover, name, value)
        discover.SETTLE = settle
        p.saved.clear()
        await p.stop()
        await host.http.close()


class Flow:
    """The dialog of the settings, with someone who types these answers."""

    def __init__(self, *codes):
        self.codes, self.errors = list(codes), []

    def tell(self, *_):
        pass

    async def ask(self, *_, error=None, **__):
        self.errors.append(error)
        return {"code": self.codes.pop(0)}


async def test_samsung_pairing(http):
    info, reply = {"PowerState": "on", "modelName": "QE55Q70"}, []

    async def tv(req):
        ws = web.WebSocketResponse()
        await ws.prepare(req)
        if reply:
            await ws.send_json(reply[0])
        await ws.close()
        return ws

    runner, port = await serve(web.get("/tv", tv))
    real = tizen.about, tizen.dial, tizen.reachable

    async def about(hub, address):
        return {"device": info}

    async def reachable(address, port):
        return port == 8000

    async def dial(hub, address, token=None):
        return await hub.http.ws_connect(f"ws://127.0.0.1:{port}/tv")

    tizen.about, tizen.dial, tizen.reachable = about, dial, reachable
    device = {"name": "TV", "address": "127.0.0.1", "kind": "tizen"}
    pair = lambda: tizen.pair(Hub(http), Flow(), device)  # noqa: E731
    try:
        reply[:] = [{"event": "ms.channel.unauthorized"}]
        await refused(pair(), "remotes.samsung_blocked")
        reply.clear()
        await refused(pair(), "remotes.samsung_blocked")
        info["modelName"] = "UE55H6400"
        await refused(pair(), "remotes.samsung_old")
        info.update(modelName="QE55Q70", PowerState="standby")
        await refused(pair(), "remotes.cannot_reach")
        assert "token" not in device
        info["PowerState"], reply[:] = "on", [{"event": "ms.channel.connect", "data": {"token": 4242}}]
        await pair()
        assert device["token"] == "4242"
    finally:
        tizen.about, tizen.dial, tizen.reachable = real
        await runner.cleanup()


async def test_android_pairing():
    """The code: a wrong one, then a window closed on the TV, then the right one."""
    try:
        from androidtvremote2 import ConnectionClosed, InvalidAuth
    except ImportError:
        print("test_android_pairing skipped: androidtvremote2 is missing")
        return
    started, given = [], []

    class Remote:
        async def async_generate_cert_if_missing(self):
            pass

        async def async_get_name_and_mac(self):
            return "Shield", "aa:bb"

        async def async_start_pairing(self):
            started.append(1)

        async def async_finish_pairing(self, code):
            given.append(code)
            if len(given) < 3:
                raise (InvalidAuth, ConnectionClosed)[len(given) - 1]("no")

        def disconnect(self):
            given.append("closed")

    real, androidtv.client = androidtv.client, lambda hub, address: Remote()
    try:
        flow, device = Flow("000000", "11aa22", " 3b4c5d "), {"name": "", "address": "127.0.0.1"}
        await androidtv.pair(Hub(None), flow, device)
        assert given == ["000000", "11AA22", "3B4C5D", "closed"] and len(started) == 3, "each try asks the TV for a new code"
        assert flow.errors == [None, "remotes.wrong_code", "remotes.wrong_code"] and device == {"name": "Shield", "address": "127.0.0.1", "mac": "aa:bb"}
    finally:
        androidtv.client = real


async def test_plugin():
    host = Host()
    p = remotes.Remotes(host, HERE)
    p.scanned = True

    async def nothing(http, nets):
        return [{"kind": "roku", "address": "127.0.0.7", "name": "Bedroom", "detail": "Stick"},
                {"kind": "broadlink", "id": "aabbccddeeff", "address": "127.0.0.8", "mac": "aabbccddeeff", "type": 0x649B, "locked": False, "name": "RM4", "detail": "", "radio": True}]

    discover.scan = nothing
    await p.start()
    assert host.state["remotes"] == {"count": 0, "devices": {}} and p.status()[0] == "warn"
    say = lambda r: json.loads(r.text)  # noqa: E731
    for role in ("view", "control"):
        for call in (p.manage_get(Req(role=role)), p.manager.post(Req({"do": "add"}, role=role))):
            try:
                await call
                raise AssertionError("only an admin manages the devices")
            except web.HTTPForbidden:
                pass
    await p.manage_get(Req())
    await p._seek()
    listed = say(await p.manage_get(Req()))
    assert [f["id"] for f in listed["found"]] == ["roku|127.0.0.7"] and not listed["items"]
    # An infrared remote starts with the codes of a brand, then learns another button from the real remote.
    for found in ("cec-client", None):
        cec.program = lambda: found
        out = await answered(p, {"do": "add"})
        kinds_shown = {c[0] for f in out["step"]["fields"] if f["key"] == "kind" for c in f["choices"]}
        assert "webos" in kinds_shown and ("cec" in kinds_shown) == bool(found), "HDMI-CEC is offered with its program only"
    out = await answered(p, {"do": "answer", "values": {"kind": "webos", "address": "not an address"}})
    assert out["step"]["error"], "a wrong address is asked again"
    out = await answered(p, {"do": "answer", "values": {"kind": "ir", "name": "Old TV"}})
    assert out["step"]["fields"][0]["key"] == "emitter", out["step"]

    class FakeBox:
        sent, learned = [], b"\x26\x00\x04\x00\x10\x10\x10\x10"

        async def call(self, name, *args):
            if name == "send_data":
                self.sent.append(args[0])
            return self.learned

    p.box = lambda emitter: FakeBox()
    out = await answered(p, {"do": "answer", "values": {"emitter": "broadlink|aabbccddeeff", "brand": "samsung"}})
    assert out["step"]["done"] and not out["step"].get("error"), out["step"]
    row = out["items"][0]
    assert row["label"] == "Old TV" and {"learn", "codes", "drop", "remove"} <= {a["do"] for a in row["actions"]}
    await asyncio.sleep(0.1)
    state = host.state["remotes"]["devices"]
    assert state["default"] == state[row["id"]] and state["default"]["online"] and state["default"]["power"] is None and "power" in state["default"]["keys"]
    await p.key(key="volume_up")
    assert FakeBox.sent == [infrared.to_packet(infrared.nec(7, 7, samsung=True))]
    await p.power()
    assert len(FakeBox.sent) == 2
    await p.power(mode="on")
    assert FakeBox.sent[-1] == infrared.to_packet(infrared.nec(7, 0x99, samsung=True))
    await refused(p.key(key="subtitles"))
    await refused(p.volume(value=0.5))
    await refused(p.key(device="gone", key="ok"))
    await answered(p, {"do": "learn", "id": row["id"]})
    out = await answered(p, {"do": "answer", "values": {"key": "My.scene{x}"}})
    assert "Myscenex" in p.adapters[row["id"]].keys and out["step"]["fields"], "a learned button has a name that is safe in a path"
    await p.manager.post(Req({"do": "cancel"}))
    # It comes back after a restart, with nothing secret in what the screens read.
    p.saved[0]["key"] = SECRET
    p.save()
    await p.stop()
    host.state.clear()
    q = remotes.Remotes(host, HERE)
    await q.start()
    assert q.adapters and SECRET not in json.dumps(host.state)
    q.box = p.box
    assert SECRET not in (await q.manage_get(Req())).text
    keys = say(await q.keys_route(Req(device="default")))
    assert keys[0]["value"] == "Myscenex" and next(k for k in keys if k["value"] == "volume_up")["label"] != "remotes.key_volume_up"
    out = say(await q.manager.post(Req({"do": "remove", "id": row["id"]})))
    assert not out["items"] and not q.adapters
    await q.stop()
    await host.http.close()


async def test_order():
    """The first device stays the first one, whatever was paired again, and a box is found again under its new address."""
    host = Host()
    p = remotes.Remotes(host, HERE)
    p.scanned = True
    away = asyncio.Event()

    class Fake(base.Adapter):
        kind, icon, keys = "roku", "tv", ("ok",)

        async def run(self):
            await away.wait()

    async def pair(hub, flow, device):
        await flow.ask("Code", [hub.code_field()])

    async def scan(http, nets):
        return [{"kind": "broadlink", "id": "box", "address": "127.0.0.9", "mac": "aabbccddeeff", "type": 1, "locked": False, "name": "RM4", "detail": "", "radio": False}]

    kinds, remotes.KINDS = remotes.KINDS, {**remotes.KINDS, "roku": (Fake, pair, *remotes.KINDS["roku"][2:])}
    real, discover.scan = discover.scan, scan
    try:
        await p.start()
        for id, address in (("one", "127.0.0.1"), ("two", "127.0.0.2")):
            p.saved.append({"id": id, "kind": "roku", "name": id, "address": address})
            p._open(p.saved[-1])
        p.saved.append({"id": "box", "kind": "ir", "name": "Fan", "address": "", "codes": {}, "emitter": {"kind": "broadlink", "address": "127.0.0.8", "mac": "aabbccddeeff"}})
        await answered(p, {"do": "repair", "id": "one"})
        await refused(p.key(key="ok"))
        out = await answered(p, {"do": "answer", "values": {"code": "1"}})
        assert list(p.adapters) == ["two", "one"] and [i["id"] for i in out["items"]] == ["one", "two"]
        p._tell()
        assert p._adapter("default").device["id"] == "one" and host.state["remotes"]["devices"]["default"]["name"] == "one"
        await p._seek()
        assert p.saved[2]["emitter"]["address"] == "127.0.0.9"
        # A name typed instead of an address is looked up, and asked again when nothing has it.
        await answered(p, {"do": "edit", "id": "two"})
        out = await answered(p, {"do": "answer", "values": {"name": "two", "address": "nowhere.invalid"}})
        assert out["step"]["error"] and p.saved[1]["address"] == "127.0.0.2"
        await answered(p, {"do": "answer", "values": {"name": "Den", "address": "localhost"}})
        assert p.saved[1]["address"] == "127.0.0.1" and p.saved[1]["name"] == "Den"
        # Turned off in the middle of a pairing: nothing is opened behind its back.
        await answered(p, {"do": "repair", "id": "one"})
        await p.stop()
        await asyncio.sleep(0.05)
        assert "one" not in p.adapters and all(t.done() for t in p.tasks.values())
    finally:
        remotes.KINDS, discover.scan = kinds, real
        await host.http.close()


def test_deck():
    p = remotes.Remotes.__new__(remotes.Remotes)
    d = {"online": True, "power": True, "muted": True, "volume": 0.4, "app": "nf", "can": [],
         "keys": ["power", "up", "down", "left", "right", "ok", "back", "volume_up", "volume_down", "mute"]}
    lists = {"default": {"apps": [{"id": "nf", "name": "Netflix"}], "sources": []}}
    p.host = type("Host", (), {"state": {"remotes": {"devices": {"default": d}}, "remotes_lists": lists}})()
    deck = lambda kind, wide, high, **w: p.stream_deck({"type": f"remotes.{kind}", **w}, wide, high)  # noqa: E731
    pad = {f["do"][0]["key"]: f["at"] for f in deck("pad", 3, 3)["faces"]}
    assert pad["ok"] == [1, 1] and pad["up"] == [1, 0] and pad["right"] == [2, 1]
    assert [f["hold"][0]["key"] for f in deck("pad", 2, 2)["faces"]] == ["ok"] * 4
    two = deck("keys", 1, 2, group="volume")["faces"]
    assert [f["do"][0]["key"] for f in two] == ["volume_up", "volume_down"] and two[1]["hold"][0]["key"] == "mute"
    app = deck("launch", 2, 2)
    assert app["more"] and app["faces"][0]["fill"] == "on" and app["faces"][0]["do"] == [{"do": "remotes.open_app", "device": "default", "app": "nf"}]
    row = deck("remote", 2, 6, power="amp")
    assert row["more"] and row["faces"][0]["do"] == [{"do": "remotes.power", "device": x, "mode": "off"} for x in ("default", "amp")]
    grid = deck("remote", 5, 3)["faces"]
    assert len({tuple(f["at"]) for f in grid}) == len(grid) == 11


async def main():
    test_deck()
    async with aiohttp.ClientSession() as http:
        await test_webos(http)
        await test_tizen(http)
        await test_samsung_pairing(http)
        await test_roku(http)
        await test_denon()
        await test_musiccast(http)
    await test_cec()
    test_infrared_codes()
    test_who_is_it()
    await test_sweep()
    await test_android_pairing()
    await test_plugin()
    await test_order()
    print("remotes OK")


asyncio.run(main())
