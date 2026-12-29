import asyncio
import json
import re
import subprocess

from ..xdg import arun, clean_env, die_with_parent, which

NORM = 65536
WATCHED = re.compile(rb"on (sink|source|card) #|on server")
MISSING_RECHECK = 60
_cache = {}
_watch = None
_missing = [False]


def available():
    return which("pactl") is not None


def _level(volume):
    values = [c.get("value", 0) for c in (volume or {}).values() if isinstance(c, dict)]
    return round(sum(values) / len(values) / NORM, 2) if values else 0.0


async def _subscribe(live):
    while True:
        try:
            proc = await asyncio.create_subprocess_exec("pactl", "subscribe", env=clean_env(), stdin=subprocess.DEVNULL,
                                                        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, preexec_fn=die_with_parent)
        except OSError:
            _missing[0] = True
            await asyncio.sleep(MISSING_RECHECK)
            continue
        _missing[0] = False
        try:
            live.set()
            async for line in proc.stdout:
                if WATCHED.search(line):
                    _cache.clear()
        finally:
            live.clear()
            _cache.clear()
            if proc.returncode is None:
                proc.kill()
            await proc.wait()
        await asyncio.sleep(5)


async def _cached(key, read):
    global _watch
    if _watch is None or _watch[0].done():
        live = asyncio.Event()
        _watch = (asyncio.create_task(_subscribe(live)), live)
    if not _watch[1].is_set():
        if _missing[0]:
            raise RuntimeError("pactl not found")
        return await read()
    if key not in _cache:
        _cache[key] = asyncio.ensure_future(read())
    try:
        return await asyncio.shield(_cache[key])
    except Exception:
        _cache.pop(key, None)
        raise


async def _nodes(kind):
    data = json.loads(await arun("pactl", "-f", "json", "list", kind) or "[]")
    out = []
    for node in data:
        props = node.get("properties") or {}
        out.append({"name": node.get("name", ""), "description": node.get("description", ""), "volume": _level(node.get("volume")),
                    "muted": bool(node.get("mute")), "monitor": props.get("device.class") == "monitor" or node.get("name", "").endswith(".monitor"),
                    "class": props.get("media.class", ""), "props": props})
    return out


async def nodes(kind="sinks"):
    return await _cached(("nodes", kind), lambda: _nodes(kind))


async def twin(name):
    """The output that feeds a virtual microphone, or None for a real one."""
    sinks = {n["name"]: n for n in await nodes("sinks")}
    source = next((n for n in await nodes("sources") if n["name"] == name), None)
    group = source and source["props"].get("node.link-group")
    if sink := group and next((n for n in sinks.values() if n["props"].get("node.link-group") == group), None):
        return sink
    if source and not source["monitor"] and "pulse.module.id" in source["props"]:
        for module in json.loads(await arun("pactl", "-f", "json", "list", "modules") or "[]"):
            args = dict(a.split("=", 1) for a in (module.get("argument") or "").split() if "=" in a)
            if module.get("name") == "module-remap-source" and args.get("source_name") == name:
                name = args.get("master", "")
    return sinks.get(name.removesuffix(".monitor")) if name.endswith(".monitor") else None


async def default(kind="sink"):
    return await _cached(("default", kind), lambda: _default(kind))


async def _default(kind):
    return (await arun("pactl", f"get-default-{kind}")).strip()


async def set_volume(kind, name, value):
    await arun("pactl", f"set-{kind}-volume", name, f"{round(min(max(float(value), 0.0), 1.0) * 100)}%")
    _cache.clear()


async def set_default(kind, name):
    await arun("pactl", f"set-default-{kind}", name)
    _cache.clear()


async def set_mute(kind, name, muted):
    await arun("pactl", f"set-{kind}-mute", name, "1" if muted else "0")
    _cache.clear()
