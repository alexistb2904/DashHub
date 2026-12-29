import asyncio
import json
import os
import sys
import tempfile
from pathlib import Path
from unittest import mock

SERVER = Path(__file__).resolve().parents[2]
os.environ["DASHHUB_DATA"] = tempfile.mkdtemp()
sys.path.insert(0, str(SERVER))

from dashhub.core import i18n  # noqa: E402
from dashhub.core.paths import raw_settings  # noqa: E402
from dashhub.extensions.host import Host as RealHost  # noqa: E402

real = RealHost({"disabled": ["weather"], "opted": []})
real.discover()
quiet = [p.id for p in real.plugins.values() if p.opt_in]
assert {"hue", "elgato", "twitch", "youtube", "spotify", "homeassistant", "obs", "streamlabs"} <= set(quiet), quiet
assert not any(real.enabled(real.plugins[i]) for i in quiet)
assert real.enabled(real.plugins["media"]) == (sys.platform != "darwin")
assert real.enabled(real.plugins["calendar"]) and real.enabled(real.plugins["websites"]), "on from the start"
assert not real.enabled(real.plugins["weather"]) and real.enabled(real.plugins["flow"])
for p in real.plugins.values():
    shadowed = [a for a in ("id", "name", "icon", "description", "category", "presets", "settings", "widgets", "extends", "credits") if callable(getattr(p, a))]
    assert not shadowed, (p.id, shadowed)
    defaults = {w["type"]: {"w": w["w"], "h": w["h"], **{f["key"]: f["default"] for f in w.get("fields", []) if "default" in f}}
                for w in p.widgets}
    acts = {f"{p.id}.{k}": {f["key"]: f["default"] for f in m["fields"] if "default" in f} for k, (m, _) in p.declared("action").items()}
    seen = {}
    for x in RealHost._presets(p):
        if x.get("hidden"):
            continue
        widget = {k: v for k, v in x["widget"].items() if k not in ("label", "icon", "iconOn")}
        if widget["type"] in defaults:
            assert any(defaults[widget["type"]].get(k) != v for k, v in widget.items() if k != "type"), (p.id, x["label"], "repeats its widget")
        widget["actions"] = [{**acts.get(a["do"], {}), **a} for a in widget.get("actions", [])]
        same = seen.setdefault(json.dumps(widget, sort_keys=True), x["label"])
        assert same == x["label"], (p.id, x["label"], "repeats", same)
real.opted.add("hue")
assert real.enabled(real.plugins["hue"]) and not real.enabled(real.plugins["elgato"])
later = RealHost({"disabled": ["weather"], "opted": []})
later.enable_on_start("elgato")
later.enable_on_start("weather")
assert later.enabled(real.plugins["elgato"]) and later.enabled(real.plugins["weather"])
assert "elgato" in raw_settings()["opted"] and "weather" not in raw_settings()["disabled"]

if system_audio := real.plugins.get("windows"):
    meta, mute_mic = system_audio.declared("action")["mic_mute"]
    assert meta["active"] == "windows.mic_muted"
    mock_endpoint = mock.Mock if os.name == "nt" else mock.AsyncMock
    with mock.patch(f"{type(system_audio).__module__}.master_volume", mock_endpoint(return_value=(0.5, False))) as level:
        asyncio.run(mute_mic())
        assert level.call_args_list == [mock.call(microphone=True), mock.call(mute=True, microphone=True)]

real.actions.update({"spotify.like": None, "media.toggle": None, "googlehome.ask": None, "googlehome.device": None, "template.toggle": None,
                     "template.add": None})
media_player, spotify_player = {"type": "media.player"}, {"type": "spotify.player"}
assert real.widget_may(media_player, "media.toggle") and real.widget_may(media_player, "spotify.like")
assert real.widget_may(spotify_player, "spotify.like") and not real.widget_may(spotify_player, "media.toggle")
assert real.widget_may({"type": "googlehome.device"}, "googlehome.device") and not real.widget_may({"type": "googlehome.device"}, "googlehome.ask")
assert real.widget_may({"type": "googlehome.assistant"}, "googlehome.ask")
real.actions.update({"homeassistant.service": None, "homeassistant.area_lights": None})
assert real.widget_may({"type": "homeassistant.room"}, "homeassistant.area_lights")
assert not real.widget_may({"type": "homeassistant.room"}, "homeassistant.service"), "a card never calls an arbitrary Home Assistant service"
assert not real.widget_may({"type": "googlehome.assistant", "review": True}, "googlehome.ask"), "an imported widget waits for approval"
for p in real.plugins.values():
    for w in p.widgets:
        assert all(do.startswith(f"{p.id}.") for do in w.get("may", [])), (w["type"], w.get("may"))

seen = []
real.notify_sink = seen.append
media = real.plugins["media"]
for n in range(32):
    media.record("star", f"Event {n}", "body", banner=n == 31)
feed = real.state["media_feed"]
assert len(feed) == 30 and feed[-1]["title"] == "Event 31" and feed[0]["title"] == "Event 2" and feed[-1]["icon"] == "star"
assert [item["title"] for item in seen] == ["Event 31"]
media.notify("Tap", page="p2", actions=[{"do": "media.toggle"}])
tapped = seen[-1]
assert tapped["page"] == "p2" and tapped["tap"] and real.taps[tapped["id"]] == [{"do": "media.toggle"}] and "open" not in tapped

assert i18n.t("shared.player_pause", media.folder / "locales") == "Pause" and i18n.t("shared.player_pause") == "shared.player_pause"
assert "shared.player_pause" in i18n.catalog(i18n.SHARED)

print("bundled extensions: ok")
