"""Python side of plugins/_shared/studio.js, for programs that stream."""
import asyncio

import aiohttp

from ..stream_deck import keyart


class AuthFailed(Exception):
    pass


def span(seconds):
    s = int(max(0, seconds))
    return f"{s // 3600}:{s % 3600 // 60:02}:{s % 60:02}" if s >= 3600 else f"{s // 60:02}:{s % 60:02}"


def stream_deck(plugin, w, wide, high):
    state, kind, keys = plugin.host.state, str(w.get("type")).partition(".")[2], wide * high
    s = state.get(plugin.id) or {}
    if kind == "events":
        feed = (state.get(f"{plugin.id}_feed") or [])[::-1][:keys]
        return {"faces": [{"t": "words", "text": e.get("title") or "", "icon": e.get("icon")} for e in feed]} if feed else keyart.away("list")
    if not s.get("connected"):
        return keyart.away({"status": "pulse", "mixer": "sliders"}.get(kind, "video"))
    if kind == "scenes":
        scenes, now = s.get("scenes") or [], s.get("scene")
        if not scenes:
            return keyart.away("video")
        if keys == 1:
            after = scenes[(scenes.index(now) + 1) % len(scenes)] if now in scenes else scenes[0]
            return {"faces": [{"t": "words", "text": now or "", "icon": "broadcast" if s.get("streaming") else "video",
                               "do": [{"do": f"{plugin.id}.scene", "scene": after}]}]}
        return {"faces": [{"t": "words", "text": n, "fill": "on" if n == now else None,
                           "do": None if n == now else [{"do": f"{plugin.id}.scene", "scene": n}]} for n in scenes], "more": True}
    if kind == "mixer":
        volume, muted = s.get("volume") or {}, s.get("muted") or {}
        picked = [n for n in ((x.get("value") if isinstance(x, dict) else x) for x in w.get("inputs") or []) if n in volume]
        names = picked or [n for n in s.get("mixer") or [] if n in volume]
        return {"faces": [{"t": "ring", "ratio": keyart.part(keyart.number(volume[n])), "icon": "volume-off" if muted.get(n) else "volume", "foot": n,
                           "off": bool(muted.get(n)), "do": [{"do": f"{plugin.id}.mute", "input": n}],
                           "slide": {"at": keyart.part(keyart.number(volume[n])), "do": {"do": f"{plugin.id}.set_volume", "input": n}, "key": "level", "most": 100}}
                          for n in names], "more": True} if names else keyart.away("sliders")
    if kind != "status":
        return None
    st, clock = state.get(f"{plugin.id}_stats") or {}, state.get(f"{plugin.id}_time") or {}

    def out(on, icon, spent, alert=False):
        return keyart.big(spent or "00:00", icon=icon, fill=keyart.ALERT if alert else "on") if on else {"t": "icon", "icon": icon, "off": True}

    stream = out(s.get("streaming"), "broadcast", clock.get("stream"), s.get("reconnecting") or st.get("dropping_now"))
    record = out(s.get("recording"), "pause" if s.get("paused") else "record", clock.get("record"))
    stats = [keyart.big(keyart.fmt(keyart.number(st[key]), how), icon=icon, foot=plugin.t(unit, n="").strip() if unit else "", fill=keyart.ALERT if st.get(alert) else None)
             for key, icon, how, unit, alert in (("dropped_pct", "pulse", "percent", "", "dropping_now"), ("bitrate", "upload", "full", "shared.studio_kbps", ""),
                                                 ("cpu", "cpu", "percent", "", ""), ("fps", "film", None, "shared.studio_fps", ""),
                                                 ("disk", "disk", "full", "shared.studio_gb", "low_disk"), ("memory", "memory", "full", "shared.studio_mb", ""))
             if key in st]
    if keys == 1:
        return {"faces": [stream if s.get("streaming") or not s.get("recording") else record]}
    return {"faces": [stream, record, *stats][:keys]}


async def stay_connected(name, session, offline):
    wait = 2
    while True:
        try:
            await session()
            offline("off")
            wait = 1
        except AuthFailed:
            offline("auth")
            wait = 60
        except (aiohttp.ClientError, OSError, asyncio.TimeoutError, ConnectionError):
            offline("off")
        except asyncio.CancelledError:
            raise
        except Exception as e:
            print(f"{name}: {e!r}", flush=True)
            offline(str(e) or type(e).__name__)
        await asyncio.sleep(wait)
        wait = min(wait * 2, 30)
