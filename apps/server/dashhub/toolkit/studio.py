"""Python side of plugins/_shared/studio.js, for programs that stream."""
import asyncio

import aiohttp

from ..api import field
from ..stream_deck import keyart

_COLOR = {"brightness": (-1, 1, 0), "saturation": (-1, 5, 0), "gamma": (-3, 3, 0), "hue_shift": (-180, 180, 0)}
_CHROMA = {"similarity": (1, 1000, 400), "smoothness": (1, 1000, 80)}
_KEY = {"similarity": (1, 1000, 80), "smoothness": (1, 1000, 50)}
# The sliders of each kind of OBS filter, as (lowest, highest, default). Streamlabs still makes the first version of each.
FILTER_LEVELS = {
    "color_filter": {"opacity": (0, 100, 100), "contrast": (-2, 2, 0), **_COLOR},
    "color_filter_v2": {"opacity": (0, 1, 1), "contrast": (-4, 4, 0), **_COLOR},
    "chroma_key_filter": {"opacity": (0, 100, 100), **_CHROMA},
    "chroma_key_filter_v2": {"opacity": (0, 1, 1), **_CHROMA},
    "color_key_filter": {"opacity": (0, 100, 100), **_KEY},
    "color_key_filter_v2": {"opacity": (0, 1, 1), **_KEY},
    "sharpness_filter": {"sharpness": (0, 1, 0.08)},
    "sharpness_filter_v2": {"sharpness": (0, 1, 0.08)},
    "scroll_filter": {"speed_x": (-500, 500, 0), "speed_y": (-500, 500, 0)},
    "gain_filter": {"db": (-30, 30, 0)},
    "compressor_filter": {"threshold": (-60, 0, -18), "ratio": (1, 32, 10), "output_gain": (-32, 32, 0)},
    "limiter_filter": {"threshold": (-60, 0, -6)},
    "noise_gate_filter": {"open_threshold": (-96, 0, -26), "close_threshold": (-96, 0, -32)},
}


def filter_levels(kind, settings):
    """Where each slider of a filter stands, from 0 to 1."""
    out = {}
    for name, (low, high, default) in FILTER_LEVELS.get(kind, {}).items():
        value = (settings or {}).get(name, default)
        out[name] = round(min(1, max(0, ((value if isinstance(value, (int, float)) else default) - low) / (high - low))), 4)
    return out


def filter_value(kind, name, ratio):
    low, high, _ = FILTER_LEVELS[kind][name]
    value = low + (high - low) * min(1.0, max(0.0, float(ratio)))
    return round(value) if high - low >= 99 else round(value, 4)


def filter_fields(plugin):
    return [field("source", f"{plugin}.source", kind="remote", url=f"/p/{plugin}/filtered?levels=1", help="shared.filter_level_help"),
            field("filter", f"{plugin}.filter", kind="remote", url=f"/p/{plugin}/filters?source={{source}}&levels=1"),
            field("setting", "shared.filter_setting", kind="remote", url=f"/p/{plugin}/filter_settings?source={{source}}&filter={{filter}}")]


def follow_ups(on, off):
    """The actions that go with a key that starts and stops something, or pauses and resumes it."""
    return [field("then", f"shared.when_it_{on}s", kind="actions", when=f"mode=toggle|{on}"),
            field("else", f"shared.when_it_{off}s", kind="actions", when=f"mode=toggle|{off}")]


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
