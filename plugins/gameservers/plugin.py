import asyncio
import hashlib
import json
import re
import socket
import struct
import time

from aiohttp import web

from dashhub.stream_deck import keyart
from dashhub.api import Plugin, action, button, field, preset

TIMEOUT = 5
MAX_RESPONSE = 1 << 20
GAMES = {"minecraft": "minecraft", "mc": "minecraft", "java": "minecraft", "source": "source", "steam": "source", "a2s": "source"}
PORTS = {"minecraft": 25565, "source": 27015}
LABELS = {"minecraft": "gameservers.minecraft", "source": "gameservers.source"}
A2S_INFO = b"\xff\xff\xff\xffTSource Engine Query\x00"
FORMATTING = re.compile(r"§.")


def parse(lines):
    servers, bad, names = [], [], set()
    for raw in lines or []:
        line = str(raw or "").strip()
        if not line or line.startswith("#"):
            continue
        parts = [p.strip() for p in line.split("|")]
        if len(parts) > 1 and parts[-1].lower() in GAMES:
            game = GAMES[parts.pop().lower()]
        else:
            game = "minecraft"
        if len(parts) > 2:
            bad.append(line)
            continue
        name, address = ("", parts[0]) if len(parts) == 1 else parts
        host, port = split_address(address, PORTS[game])
        if not host:
            bad.append(line)
            continue
        shown = host if port == PORTS[game] else f"{host}:{port}"
        name = name or shown
        base, n = name, 2
        while name in names:
            name, n = f"{base} {n}", n + 1
        names.add(name)
        servers.append({"id": hashlib.sha256(f"{game}|{host}|{port}".encode()).hexdigest()[:16], "name": name, "game": game,
                        "host": host, "port": port, "address": shown})
    return servers, bad


def split_address(address, default):
    address = address.strip()
    if address.startswith("["):
        host, _, rest = address[1:].partition("]")
        port = rest[1:] if rest.startswith(":") else ""
    elif address.count(":") == 1:
        host, port = address.split(":")
    else:
        host, port = address, ""
    if not host or " " in host or "/" in host:
        return None, None
    if not port:
        return host, default
    return (host, int(port)) if port.isdigit() and 0 < int(port) < 65536 else (None, None)


def varint(n):
    out = bytearray()
    n &= 0xFFFFFFFF
    while True:
        byte, n = n & 0x7F, n >> 7
        out.append(byte | (0x80 if n else 0))
        if not n:
            return bytes(out)


def packet(pid, payload=b""):
    body = varint(pid) + payload
    return varint(len(body)) + body


def mc_string(text):
    raw = text.encode()
    return varint(len(raw)) + raw


async def read_varint(reader):
    n = 0
    for shift in range(0, 35, 7):
        byte = (await reader.readexactly(1))[0]
        n |= (byte & 0x7F) << shift
        if not byte & 0x80:
            return n
    raise ValueError("varint too long")


def take_varint(data, at):
    n = 0
    for shift in range(0, 35, 7):
        byte = data[at]
        at += 1
        n |= (byte & 0x7F) << shift
        if not byte & 0x80:
            return n, at
    raise ValueError("varint too long")


async def read_packet(reader):
    size = await read_varint(reader)
    if not 0 < size <= MAX_RESPONSE:
        raise ValueError("bad packet size")
    data = await reader.readexactly(size)
    pid, at = take_varint(data, 0)
    return pid, data[at:]


def chat_text(part):
    if isinstance(part, str):
        return part
    if isinstance(part, list):
        return "".join(chat_text(p) for p in part)
    if isinstance(part, dict):
        return chat_text(part.get("text", "")) + chat_text(part.get("extra", []))
    return ""


async def minecraft(host, port, timeout=TIMEOUT):
    reader, writer = await asyncio.wait_for(asyncio.open_connection(host, port), timeout)
    try:
        hello = varint(-1) + mc_string(host) + struct.pack(">H", port) + varint(1)
        writer.write(packet(0, hello) + packet(0))
        await writer.drain()
        pid, data = await asyncio.wait_for(read_packet(reader), timeout)
        if pid != 0:
            raise ValueError("unexpected answer")
        length, at = take_varint(data, 0)
        status = json.loads(data[at:at + length].decode("utf-8", "replace"))
        began = time.perf_counter()
        writer.write(packet(1, struct.pack(">q", 1)))
        await writer.drain()
        try:
            pid, _ = await asyncio.wait_for(read_packet(reader), timeout)
            ms = round((time.perf_counter() - began) * 1000) if pid == 1 else None
        except (asyncio.IncompleteReadError, ConnectionError):
            ms = None
    finally:
        writer.close()
    players = status.get("players") or {}
    sample = [p.get("name") for p in players.get("sample") or [] if isinstance(p, dict) and p.get("name")]
    return {"players": int(players.get("online") or 0), "max": int(players.get("max") or 0), "bots": 0,
            "motd": " ".join(FORMATTING.sub("", chat_text(status.get("description"))).split())[:200], "map": None,
            "version": str((status.get("version") or {}).get("name") or "")[:60], "sample": sample[:12], "ms": ms}


def cstring(data, at):
    end = data.index(b"\x00", at)
    return data[at:end].decode("utf-8", "replace"), end + 1


def read_info(data):
    if data[:5] != b"\xff\xff\xff\xffI":
        raise ValueError("unexpected answer")
    at = 6
    name, at = cstring(data, at)
    game_map, at = cstring(data, at)
    _, at = cstring(data, at)
    game, at = cstring(data, at)
    players, most, bots = data[at + 2], data[at + 3], data[at + 4]
    at += 9
    version, _ = cstring(data, at)
    return {"players": players, "max": most, "bots": bots, "motd": name[:200], "map": game_map[:80], "game_name": game[:60],
            "version": version[:60], "sample": []}


def a2s_info(host, port, timeout=TIMEOUT):
    family, kind, proto, _, address = socket.getaddrinfo(host, port, type=socket.SOCK_DGRAM)[0]
    with socket.socket(family, kind, proto) as sock:
        sock.settimeout(timeout)
        sock.connect(address)
        query = A2S_INFO
        for _ in range(3):
            began = time.perf_counter()
            sock.send(query)
            data = sock.recv(1400)
            if data[:5] == b"\xff\xff\xff\xffA" and len(data) >= 9:
                query = A2S_INFO + data[5:9]
                continue
            return {**read_info(data), "ms": round((time.perf_counter() - began) * 1000)}
    raise ValueError("no answer after the challenge")


async def source(host, port, timeout=TIMEOUT):
    return await asyncio.to_thread(a2s_info, host, port, timeout)


class GameServers(Plugin):
    id = "gameservers"
    scope = "network"
    name = "gameservers.name"
    description = "gameservers.description"
    icon = "gamepad"
    category = "games"
    keywords = ["Minecraft", "Steam"]
    on_demand = True
    interval = 30
    stream_deck_support = {"gameservers.status": "keys"}
    setup_help = "gameservers.servers_help"

    settings = [
        field("servers", "gameservers.servers", kind="list", quick=True, required=True, help="gameservers.servers_help"),
    ]
    widgets = [
        dict(type="gameservers.status", may=["gameservers.check"], label="gameservers.status", icon="gamepad", w=4, h=4, fields=[
            field("server", "gameservers.server", kind="remote", url="/p/gameservers/servers"),
        ]),
    ]
    presets = [
        preset("gameservers.players_online", "group", "value", w=2, h=2, label="gameservers.players_online", icon="group",
               text="{gameservers.players}"),
        button("gameservers.check_now", "refresh", "gameservers.check"),
    ]

    def stream_deck(self, w, wide, high):
        servers = [s for s in (self.host.state.get("gameservers") or {}).get("servers") or [] if not w.get("server") or s["id"] == w["server"]]
        if not servers:
            return keyart.away("gamepad")
        check = [{"do": "gameservers.check"}]

        def face(s):
            if s["up"] is False:
                return keyart.big("-", s["name"], icon="alert", fill=keyart.ALERT, do=check)
            return keyart.big("…" if s["up"] is None else str(s["players"]), s["name"], foot=f"/ {s['max']}" if s["up"] else "", do=check)

        if len(servers) == 1:
            return {"faces": [face(servers[0])]}
        head = keyart.big(str(sum(s["players"] or 0 for s in servers)), icon="group", foot=f"{sum(s['up'] is True for s in servers)}/{len(servers)}",
                          fill=keyart.ALERT if any(s["up"] is False for s in servers) else None, do=check)
        return {"faces": [head, *map(face, servers)], "more": True}

    async def start(self):
        self.lock = asyncio.Lock()
        self.runs = {}
        self.bad = []
        self._load()
        self.publish(self._state())

    async def configure(self):
        self._load()
        self.publish(self._state())

    def _load(self):
        servers, self.bad = parse(self.config.get("servers"))
        old = self.runs
        self.runs = {s["id"]: {**(old.get(s["id"]) or {"up": None, "info": {}, "reason": None}), "server": s} for s in servers}

    def routes(self):
        return [("GET", "servers", self._servers_route)]

    async def _servers_route(self, _):
        return web.json_response([{"value": "", "label": self.t("gameservers.every_server")},
                                  *({"value": r["server"]["id"], "label": r["server"]["name"]} for r in self.runs.values())])

    def status(self):
        if not self.runs:
            return self.t("gameservers.add_a_server")
        if self.bad:
            return "warn", self.t("gameservers.cant_read_lines", lines=", ".join(self.bad[:3])), "servers"
        down = [r["server"]["name"] for r in self.runs.values() if r["up"] is False]
        return self.t("gameservers.offline_now", names=", ".join(down)) if down else self.error

    async def poll(self):
        await self._check()
        return self._state()

    @action("check", "gameservers.check_the_servers_now", icon="refresh")
    async def check_now(self):
        await self._check()
        self.publish(self._state())

    async def _check(self):
        async with self.lock:
            await asyncio.gather(*(self._check_one(r) for r in list(self.runs.values())))

    async def _check_one(self, run):
        s = run["server"]
        try:
            run["info"] = await (minecraft if s["game"] == "minecraft" else source)(s["host"], s["port"])
            run["up"], run["reason"] = True, None
        except (asyncio.TimeoutError, socket.timeout):
            run["up"], run["reason"] = False, self.t("gameservers.no_answer")
        except socket.gaierror:
            run["up"], run["reason"] = False, self.t("gameservers.host_not_found")
        except (OSError, asyncio.IncompleteReadError):
            run["up"], run["reason"] = False, self.t("gameservers.cant_connect")
        except (ValueError, IndexError, TypeError, AttributeError):
            run["up"], run["reason"] = False, self.t("gameservers.not_a_server", game=self.t(LABELS[s["game"]]))

    def _state(self):
        servers = []
        for run in self.runs.values():
            s, info = run["server"], run["info"] if run["up"] else {}
            servers.append({"id": s["id"], "name": s["name"], "game": s["game"], "address": s["address"], "up": run["up"],
                            "players": info.get("players"), "max": info.get("max"), "bots": info.get("bots"), "map": info.get("map"),
                            "game_name": info.get("game_name"), "motd": info.get("motd"), "version": info.get("version"), "sample": info.get("sample") or [],
                            "ms": info.get("ms"), "reason": run["reason"]})
        return {"servers": servers, "total": len(servers), "online": sum(s["up"] is True for s in servers),
                "players": sum(s["players"] or 0 for s in servers)}
