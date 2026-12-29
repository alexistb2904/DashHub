import asyncio
import importlib.util
import json
import os
import socket
import struct
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "apps" / "server"))
os.environ["DASHHUB_DATA"] = tempfile.mkdtemp()
spec = importlib.util.spec_from_file_location("gameservers_plugin", HERE / "plugin.py")
gs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gs)

STATUS = {"version": {"name": "Paper 1.21.4", "protocol": 769}, "players": {"max": 20, "online": 3, "sample": [{"name": "Alex", "id": "0"}, {"name": "Steve", "id": "1"}]},
          "description": {"text": "§aWelcome ", "extra": [{"text": "to the "}, {"text": "§lserver", "bold": True}]}}


class Host:
    def __init__(self):
        self.state, self.data, self.http = {}, Path(os.environ["DASHHUB_DATA"]), None

    def set_state(self, key, value):
        self.state[key] = value

    def kick(self, *_):
        pass


async def fake_minecraft(seen, pong=True):
    async def handle(reader, writer):
        for _ in range(3 if pong else 2):
            size = await gs.read_varint(reader)
            seen.append(await reader.readexactly(size))
            if len(seen) == 2:
                body = json.dumps(STATUS).encode()
                writer.write(gs.packet(0, gs.varint(len(body)) + body))
            elif len(seen) == 3:
                writer.write(gs.packet(1, seen[2][1:]))
            await writer.drain()
        writer.close()

    server = await asyncio.start_server(handle, "127.0.0.1", 0)
    return server, server.sockets[0].getsockname()[1]


def info_packet(name="CS2 Retakes", game_map="de_dust2", players=7, most=10, bots=2):
    return (b"\xff\xff\xff\xffI\x11" + name.encode() + b"\x00" + game_map.encode() + b"\x00cs\x00Counter-Strike 2\x00"
            + struct.pack("<H", 730) + bytes([players, most, bots]) + b"dl\x00\x01" + b"1.40.5.6\x00")


class FakeSource(asyncio.DatagramProtocol):
    def __init__(self, challenge):
        self.challenge, self.seen = challenge, []

    def connection_made(self, transport):
        self.transport = transport

    def datagram_received(self, data, addr):
        self.seen.append(data)
        if self.challenge and data == gs.A2S_INFO:
            self.transport.sendto(b"\xff\xff\xff\xffA" + b"\x0a\x0b\x0c\x0d", addr)
        elif data in (gs.A2S_INFO, gs.A2S_INFO + b"\x0a\x0b\x0c\x0d"):
            self.transport.sendto(info_packet(), addr)


def check_parse():
    servers, bad = gs.parse(["mc.example.com", "Survival | play.example.org:25566", "Retakes | 10.0.0.5:27016 | source",
                             "[::1]:27015 | steam", "Survival | other.example.org", "bad host name", "a | b | c | d", "# note", "x:99999"])
    assert [(s["name"], s["game"], s["host"], s["port"], s["address"]) for s in servers] == [
        ("mc.example.com", "minecraft", "mc.example.com", 25565, "mc.example.com"),
        ("Survival", "minecraft", "play.example.org", 25566, "play.example.org:25566"),
        ("Retakes", "source", "10.0.0.5", 27016, "10.0.0.5:27016"),
        ("::1", "source", "::1", 27015, "::1"),
        ("Survival 2", "minecraft", "other.example.org", 25565, "other.example.org"),
    ], servers
    assert bad == ["bad host name", "a | b | c | d", "x:99999"], bad


def check_bytes():
    assert gs.varint(0) == b"\x00" and gs.varint(300) == b"\xac\x02" and gs.varint(-1) == b"\xff\xff\xff\xff\x0f"
    assert gs.take_varint(b"\xac\x02", 0) == (300, 2)
    assert gs.chat_text(STATUS["description"]) == "§aWelcome to the §lserver"
    info = gs.read_info(info_packet())
    assert (info["players"], info["max"], info["bots"], info["map"], info["motd"], info["game_name"], info["version"]) == (
        7, 10, 2, "de_dust2", "CS2 Retakes", "Counter-Strike 2", "1.40.5.6"), info
    for broken in (b"", b"\xff\xff\xff\xffm", info_packet()[:20]):
        try:
            gs.read_info(broken)
            raise AssertionError(broken)
        except (ValueError, IndexError):
            pass


async def check_minecraft():
    seen = []
    server, port = await fake_minecraft(seen)
    info = await gs.minecraft("127.0.0.1", port, 2)
    hello = seen[0]
    assert hello[0] == 0 and hello[1:6] == b"\xff\xff\xff\xff\x0f" and hello[6:16] == b"\x09127.0.0.1"
    assert hello[16:18] == struct.pack(">H", port) and hello[18:] == b"\x01", hello
    assert seen[1] == b"\x00" and seen[2] == b"\x01" + struct.pack(">q", 1)
    assert info["players"] == 3 and info["max"] == 20 and info["motd"] == "Welcome to the server" and info["version"] == "Paper 1.21.4"
    assert info["sample"] == ["Alex", "Steve"] and isinstance(info["ms"], int)
    server.close()

    seen = []
    server, port = await fake_minecraft(seen, pong=False)
    assert (await gs.minecraft("127.0.0.1", port, 2))["ms"] is None, "a server that skips the pong still counts"
    server.close()


async def check_source(challenge):
    loop = asyncio.get_running_loop()
    transport, fake = await loop.create_datagram_endpoint(lambda: FakeSource(challenge), local_addr=("127.0.0.1", 0))
    port = transport.get_extra_info("sockname")[1]
    info = await gs.source("127.0.0.1", port, 2)
    assert info["players"] == 7 and info["map"] == "de_dust2" and isinstance(info["ms"], int)
    assert fake.seen == ([gs.A2S_INFO, gs.A2S_INFO + b"\x0a\x0b\x0c\x0d"] if challenge else [gs.A2S_INFO]), fake.seen
    transport.close()
    return port


async def main():
    check_parse()
    check_bytes()
    await check_minecraft()
    await check_source(challenge=True)
    await check_source(challenge=False)

    seen = []
    mc, mc_port = await fake_minecraft(seen)
    loop = asyncio.get_running_loop()
    transport, _ = await loop.create_datagram_endpoint(lambda: FakeSource(True), local_addr=("127.0.0.1", 0))
    src_port = transport.get_extra_info("sockname")[1]
    closed = socket.socket()
    closed.bind(("127.0.0.1", 0))
    dead_port = closed.getsockname()[1]
    closed.close()

    host = Host()
    plugin = gs.GameServers(host, HERE)
    plugin.config = {"servers": []}
    await plugin.start()
    assert "add the address" in plugin.status().lower() and host.state["gameservers"]["total"] == 0
    plugin.config = {"servers": [f"Survival | 127.0.0.1:{mc_port}", f"Retakes | 127.0.0.1:{src_port} | source",
                                 f"Gone | 127.0.0.1:{dead_port}", "nope nope"]}
    await plugin.configure()
    assert plugin.status()[0] == "warn" and "nope nope" in plugin.status()[1]
    state = await plugin.poll()
    s = {x["name"]: x for x in state["servers"]}
    assert s["Survival"]["up"] is True and s["Survival"]["players"] == 3 and s["Survival"]["map"] is None
    assert s["Retakes"]["up"] is True and s["Retakes"]["map"] == "de_dust2" and s["Retakes"]["bots"] == 2
    assert s["Gone"]["up"] is False and s["Gone"]["players"] is None and s["Gone"]["reason"] == "Can't connect to it."
    assert state["players"] == 10 and state["online"] == 2 and state["total"] == 3
    plugin.config["servers"] = plugin.config["servers"][:3]
    await plugin.configure()
    assert plugin.status() == "Offline: Gone"

    plugin.host.state = {"gameservers": {"servers": [{"id": "a", "name": "Survival", "up": True, "players": 3, "max": 20},
                                                     {"id": "b", "name": "Gone", "up": False, "players": None, "max": None}]}}
    head, up, down = plugin.stream_deck({}, 3, 1)["faces"]
    assert (head["text"], head["foot"], up["text"], up["foot"]) == ("3", "1/2", "3", "/ 20") and head["fill"] == down["fill"] != up.get("fill")
    assert plugin.stream_deck({"server": "a"}, 1, 1)["faces"][0]["do"] == [{"do": "gameservers.check"}]

    mc.close()
    transport.close()
    await plugin.stop()


asyncio.run(main())
print("gameservers: ok")
