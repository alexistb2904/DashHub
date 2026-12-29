"""OSC against a simulated app on this machine, through real UDP."""
import asyncio
import importlib
import importlib.util
import json
import os
import socket
import struct
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

from aiohttp import web

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "apps" / "server"))
os.environ["DASHHUB_DATA"] = tempfile.mkdtemp()
spec = importlib.util.spec_from_file_location("dashhub_ext_osc", HERE / "plugin.py", submodule_search_locations=[str(HERE)])
osc = importlib.util.module_from_spec(spec)
sys.modules["dashhub_ext_osc"] = osc
spec.loader.exec_module(osc)
wire = importlib.import_module("dashhub_ext_osc.wire")


class Host:
    """The parts of the real host a surface drives."""

    def __init__(self):
        self.state, self.data, self.deck, self.watchers = {}, Path(tempfile.mkdtemp()), {}, {}
        self.ran, self.moved, self.woken = [], [], 0
        self.controls = {"windows.volume": ({"value": "windows.volume", "label": "Volume", "fields": []}, None)}
        self.actions = {"windows.mute": ({"active": "windows.muted", "label": "Mute", "fields": []}, None)}
        self.usage = SimpleNamespace(changed=lambda: None)

    def set_state(self, key, value):
        self.state[key] = value
        for callback in tuple(self.watchers.get(key, ())):
            callback(value, 0)

    def observe_state(self, key, callback):
        self.watchers.setdefault(key, set()).add(callback)
        return lambda: self.watchers[key].discard(callback)

    def kick(self, *_):
        pass

    def wake_automations(self):
        self.woken += 1

    async def run(self, actions):
        self.ran.append(actions)
        return {"client": [], "errors": []}

    async def set_control(self, widget, value):
        self.moved.append((widget["control"], round(value, 3)))
        self.set_state("windows", {**self.state.get("windows", {}), "volume": value})


class Req(dict):
    def __init__(self, body=None, role="admin", **query):
        super().__init__(role=role)
        self.body, self.query, self.content_length = body, query, 10

    async def json(self):
        return self.body


async def until(check, what, seconds=8):
    for _ in range(int(seconds / 0.02)):
        if check():
            return
        await asyncio.sleep(0.02)
    raise AssertionError(f"never happened: {what}")


async def answered(manager, body):
    out = json.loads((await manager.post(Req(body))).text)
    for _ in range(400):
        if not out["step"] or not out["step"].get("busy") or out["step"].get("text"):
            return out
        await asyncio.sleep(0.02)
        out = json.loads((await manager.get(Req(step="1"))).text)
    raise AssertionError("still busy")


def free():
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def test_wire():
    known = b"/oscillator/4/frequency\0,f\0\0" + struct.pack(">f", 440.0)
    assert wire.pack("/oscillator/4/frequency", [440.0]) == known, "the example of the OSC specification"
    values = [1, -2, 0.5, "héllo", "", True, False, 2**40, b"abc"]
    assert wire.unpack(wire.pack("/a", values)) == [("/a", values)]
    assert wire.unpack(wire.pack("/a")) == [("/a", [])]
    bundle = b"#bundle\0" + b"\0" * 8 + b"".join(struct.pack(">i", len(m)) + m for m in (wire.pack("/a", [1]), wire.pack("/b", ["x"])))
    assert wire.unpack(bundle) == [("/a", [1]), ("/b", ["x"])]
    nested = wire.pack("/a")
    for _ in range(6):
        nested = b"#bundle\0" + b"\0" * 8 + struct.pack(">i", len(nested)) + nested
    for junk in (b"", b"/a", b"hello\0\0\0", b"/a\0\0,i\0\0", b"/a\0\0,b\0\0\x7f\xff\xff\xff", b"/a\0\0,s\0\0abc", b"#bundle\0" + b"\0" * 8 + b"\0\0\0\xff", nested, os.urandom(64)):
        try:
            wire.unpack(junk)
        except ValueError:
            continue
        assert junk == b"never", f"accepted {junk!r}"
    for address in ("", "/", "a", "/a b", "/a\n", "/*", "/a" * 200, "/é"):
        assert not wire.valid_address(address), address
    assert osc.typed('1, 0.5, hello, true, "2, 3"') == [1, 0.5, "hello", True, "2, 3"]
    assert osc.typed("1, 2", "float") == [1.0, 2.0] and osc.typed("a, b", "text") == ["a, b"] and osc.typed("x", "none") == []


async def test_plugin():
    got = []
    loop = asyncio.get_running_loop()

    class App(asyncio.DatagramProtocol):
        def datagram_received(self, data, addr):
            got.extend(wire.unpack(data))

    app, _ = await loop.create_datagram_endpoint(App, local_addr=("127.0.0.1", 0))
    app_port, listen, answers = app.get_extra_info("sockname")[1], free(), free()
    host = Host()
    p = osc.Osc(host, HERE)
    p.config = {"port": listen}
    await p.start()
    assert p.status()[0] == "warn"
    try:
        await p.send(address="/a")
        raise AssertionError
    except RuntimeError:
        pass
    for manager in (p.manager, p.learning):
        for call in (manager.get(Req(role="control")), manager.post(Req({"do": "add"}, role="view"))):
            try:
                await call
                raise AssertionError("only an admin changes this")
            except web.HTTPForbidden:
                pass
    # Adding an app: its ports are filled in, a wrong or public address is refused.
    await answered(p.manager, {"do": "add"})
    out = await answered(p.manager, {"do": "answer", "values": {"app": "vrchat"}})
    assert out["step"]["values"]["port"] == 9000 and out["step"]["values"]["answers"] == 9001
    for wrong in ({"host": "8.8.8.8", "port": 9000}, {"host": "127.0.0.1", "port": 0}, {"host": "127.0.0.1", "port": 9000, "answers": 80}):
        out = await answered(p.manager, {"do": "answer", "values": wrong})
        assert out["step"]["error"], wrong
    out = await answered(p.manager, {"do": "answer", "values": {"name": "My VRChat", "host": "127.0.0.1", "port": app_port, "answers": answers}})
    assert out["step"]["done"] and out["items"][0]["label"] == "My VRChat", out
    target = p.targets[0]["id"]
    await p.press(address="/input/Jump")
    await until(lambda: len(got) == 2, "a press and its release")
    assert got == [("/input/Jump", [1]), ("/input/Jump", [0])]
    got.clear()
    host.state["media"] = {"title": "Song"}
    await p.chatbox(text="Now: {media.title}")
    await p.toggle(address="/x")
    await p.toggle(address="/x")
    await p.level(0.25, address="/fader", low=-1, high=1)
    await p.send(address="/many", value="1, 0.5, hi")
    await until(lambda: len(got) == 5, "every message")
    assert got == [("/chatbox/input", ["Now: Song", True, False]), ("/x", [1]), ("/x", [0]), ("/fader", [-0.5]), ("/many", [1, 0.5, "hi"])]
    await until(lambda: host.state["osc"]["levels"].get("default", {}).get("/fader") == {"-1_1": 0.25}, "the fader shows its level")
    # The app answers: the fader and the button follow.
    app.sendto(wire.pack("/fader", [1.0]), ("127.0.0.1", answers))
    app.sendto(wire.pack("/x", [True]), ("127.0.0.1", answers))
    app.sendto(b"junk", ("127.0.0.1", answers))
    await until(lambda: host.state["osc"]["levels"]["default"]["/fader"] == {"-1_1": 1.0} and host.state["osc"]["on"][target].get("/x"), "what the app says is shown")
    listed = json.loads((await p._addresses_route(Req(kind="any", target="default"))).text)
    assert {"/input/Jump", "/fader"} <= {a["value"] for a in listed}

    # Learning a fader of the app, which then moves the volume of DashHub.
    out = await answered(p.learning, {"do": "add"})
    asyncio.get_running_loop().call_later(0.2, lambda: app.sendto(wire.pack("/learned", [0.4]), ("127.0.0.1", listen)))
    await answered(p.learning, {"do": "answer", "values": {"how": "learn"}})
    for _ in range(200):
        out = json.loads((await p.learning.get(Req(step="1"))).text)
        if not out["step"].get("busy"):
            break
        await asyncio.sleep(0.02)
    assert out["step"]["text"] == "/learned", out["step"]
    out = await answered(p.learning, {"do": "answer", "values": {"in_does": "slider", "control": "nothing.there"}})
    assert out["step"]["error"]
    host.set_state("windows", {"volume": 0.1, "muted": False})
    got.clear()
    out = await answered(p.learning, {"do": "answer", "values": {"in_name": "Big fader", "in_does": "slider", "control": "windows.volume", "in_feedback": True}})
    assert out["items"][0]["label"] == "Big fader"
    await until(lambda: ("/learned", [struct.unpack(">f", struct.pack(">f", 0.1))[0]]) in got, "the fader is told the current volume")
    # That very value coming back is an echo and moves nothing.
    app.sendto(wire.pack("/learned", [0.1]), ("127.0.0.1", listen))
    await asyncio.sleep(0.2)
    assert not host.moved
    got.clear()
    for step in range(1, 31):
        app.sendto(wire.pack("/learned", [step / 40]), ("127.0.0.1", listen))
    await until(lambda: host.moved and host.moved[-1] == ("windows.volume", 0.75), "the last position wins")
    assert len(host.moved) < 30, "a burst is not replayed one by one"
    await asyncio.sleep(1)
    assert not got, "a fader being moved is not pushed back"
    host.set_state("windows", {"volume": 0.3})
    await until(lambda: got and abs(got[-1][1][0] - 0.3) < 0.001, "it follows a change made elsewhere")

    # A button runs only what the owner wrote, whatever comes with the message, and a loop is cut.
    p.surface.rows.append({"id": "b1", "name": "Cue", "match": "/cue", "does": "button", "actions": [{"do": "windows.mute"}], "feedback": False})
    app.sendto(wire.pack("/cue", ["windows.command", "calc.exe"]), ("127.0.0.1", listen))
    await until(lambda: host.ran == [[{"do": "windows.mute"}]], "the actions of the owner run")
    await until(lambda: host.state["osc_inputs"].get("b1", {}).get("count") == 1 and host.woken, "the press is counted")
    for _ in range(50):
        app.sendto(wire.pack("/cue", []), ("127.0.0.1", listen))
    await asyncio.sleep(0.4)
    assert len(host.ran) <= 9 and p.surface.items()[1]["warn"]
    # Who may talk to it.
    assert p._allowed("127.0.0.1") and not p._allowed("192.168.1.77") and not p._allowed("8.8.8.8")
    p.config["who"] = "network"
    assert p._allowed("192.168.1.77") and not p._allowed("8.8.8.8")
    p.config["who"] = "pc"
    # A port another program holds is said, and the rest goes on.
    taken = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    taken.bind(("127.0.0.1", 0))
    p.config["port"] = taken.getsockname()[1]
    if hasattr(socket, "SO_EXCLUSIVEADDRUSE") or sys.platform != "win32":
        await p.configure()
        assert p.failed and p.status()[0] == "warn"
    taken.close()
    await p.stop()
    # It all comes back after a restart.
    p.config["port"] = listen
    q = osc.Osc(host, HERE)
    q.config = {"port": listen}
    await q.start()
    assert q.targets[0]["name"] == "My VRChat" and q.surface.rows[0]["control"] == {"control": "windows.volume"}
    out = await answered(q.manager, {"do": "remove", "id": target})
    assert not out["items"]
    await q.stop()
    app.close()


test_wire()
asyncio.run(test_plugin())
print("osc OK")
