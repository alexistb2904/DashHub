import importlib.util
import sys
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "apps" / "server"))
spec = importlib.util.spec_from_file_location("weather_plugin", HERE / "plugin.py")
weather = importlib.util.module_from_spec(spec)
spec.loader.exec_module(weather)

DATA = {
    "utc_offset_seconds": 3600, "timezone": "Europe/Paris", "elevation": 170.0,
    "current": {"temperature_2m": 3.4, "apparent_temperature": -0.6, "weather_code": 61, "is_day": 0, "relative_humidity_2m": 89,
                "wind_speed_10m": 11.2, "wind_direction_10m": 350, "wind_gusts_10m": 23.4, "visibility": 400.0, "uv_index": 0.04},
    "hourly": {"time": ["2026-12-05T20:00"], "temperature_2m": [3.2], "weather_code": [3], "is_day": [0],
               "precipitation_probability": [10], "precipitation": [0.0]},
    "daily": {"time": ["2026-12-05", "2026-12-06"], "weather_code": [61, 0], "temperature_2m_max": [5.2, 7.0],
              "temperature_2m_min": [1.6, 2.0], "sunrise": ["2026-12-05T08:05", "2026-12-06T08:06"],
              "sunset": ["2026-12-05T16:56", "2026-12-06T16:56"], "daylight_duration": [31863.2, 31790.0]},
    "minutely_15": {"time": ["2026-12-05T20:45", "2026-12-05T21:00"], "precipitation": [0.0, None]},
}
PLACE = {"name": "Lyon", "admin1": "Auvergne-Rhône-Alpes", "country": "France", "country_code": "fr", "latitude": 45.7485, "longitude": 4.8467}

out = weather.shape(DATA, None, PLACE, False, lambda key: key)
assert out["sky"]["rise"] == 1796454300, out["sky"]  # 08:05 in Paris is 07:05 UTC
assert out["sky"]["next_rise"] - out["sky"]["rise"] == 86460
assert out["condition"] == "weather.rain" and out["icon"] == "rain" and out["temp"] == 3 and out["feels"] == -1
assert out["visibility"] == 0.4 and out["uv"] == 0.0 and out["pressure"] is None
assert out["air"] is None and out["soon"] == [{"time": "20:45", "mm": 0}, {"time": "21:00", "mm": 0}]
assert out["days"][0]["rise"] == "08:05" and out["days"][0]["rain"] is None and out["days"][1]["condition"] == "weather.clear_sky"
assert out["place"]["code"] == "FR" and out["place"]["elevation"] == 170 and out["place"]["offset"] == 3600

air = {"european_aqi": 49, "us_aqi": 110, "pm2_5": 30.84, "grass_pollen": 12.3, "birch_pollen": None}
imperial = weather.shape(DATA, air, PLACE, True, lambda key: key)
assert imperial["visibility"] == 0.2 and imperial["units"]["wind"] == "mph" and imperial["place"]["elevation"] == 558
assert imperial["air"]["eu"] == 49 and imperial["air"]["pm2_5"] == 30.8 and imperial["air"]["pollen"] == {"grass": 12.3}
assert weather.shape(DATA, {"european_aqi": None}, PLACE, False, str)["air"] is None

import asyncio


class Reply:
    def __init__(self, body):
        self.body = body

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        pass

    async def json(self):
        return self.body


class Http:
    def __init__(self, results):
        self.results, self.calls = results, []

    def get(self, url, params=None):
        self.calls.append(params)
        return Reply({"results": self.results})


def plugin(city, results):
    p = weather.Weather.__new__(weather.Weather)
    p.config, p.error, p.place, p.missing = {"city": city}, None, None, None
    p.host = type("Host", (), {"http": Http(results)})()
    p.t = lambda key, **v: key
    return p


assert weather.label({"name": "Clermont-Ferrand", "admin1": "Auvergne-Rhône-Alpes", "country": "France"}) == "Clermont-Ferrand, Auvergne-Rhône-Alpes, France"
assert weather.label({"name": "Paris", "admin1": "Paris", "country": "France"}) == "Paris, France"

lost = plugin("Clermon Ferand", [])
assert asyncio.run(lost.poll()) == {"missing": "Clermon Ferand"} and lost.status() == ("error", "weather.city_not_found_status", "city")

twin = [{"name": "Paris", "admin1": "Texas", "country": "United States", "latitude": 33.6, "longitude": -95.5},
        {"name": "Paris", "admin1": "Île-de-France", "country": "France", "latitude": 48.8, "longitude": 2.3}]
picked = plugin("Paris, Île-de-France, France", twin)
try:
    asyncio.run(picked.poll())
except Exception:
    pass
sent = []
offline = plugin("Paris", twin)
offline.host.state, offline.publish = {}, sent.append
offline.http.get = mock.Mock(side_effect=OSError("offline"))
for _ in range(2):
    try:
        asyncio.run(offline.poll())
        raise AssertionError("the error goes on to the host")
    except OSError:
        offline.host.state["weather"] = {"unread": True}
assert sent == [{"unread": True}], "no forecast yet, said once"
assert picked.place["admin1"] == "Île-de-France" and picked.http.calls[0]["name"] == "Paris" and picked.missing is None

import json

from aiohttp import web


def search(role):
    p = plugin("Paris", twin)
    req = type("Req", (dict,), {"query": {"q": " Par "}})(role=role)
    try:
        return p, asyncio.run(p._cities_route(req))
    except web.HTTPForbidden:
        return p, None


for role in ("view", "control", "webhook", None):
    asked, answer = search(role)
    assert answer is None and asked.http.calls == [], role
asked, answer = search("admin")
assert asked.http.calls[0]["name"] == "Par" and [c["value"] for c in json.loads(answer.body)] == ["Paris, Texas, United States", "Paris, Île-de-France, France"]

now, often = [1796454300.0], plugin("Paris", twin)
answers = {weather.GEOCODE: {"results": twin}, weather.FORECAST: DATA, weather.AIR: {"current": air}}
often.http.get = lambda url, params=None: often.http.calls.append(url) or Reply(answers[url])
often.host.state = {}


def reads(wait=0):
    now[0] += wait
    often.http.calls.clear()
    often.host.state["weather"] = asyncio.run(often.poll()) or often.host.state.get("weather")
    return len(often.http.calls)


with mock.patch.object(weather, "time", mock.Mock(time=lambda: now[0])):
    assert [reads(), reads(299), often.interval, reads(1), often.interval] == [3, 0, 601, 2, 900], "a press soon after a read asks nothing, the timer keeps its turn"
    for again in (often.configure, often.start):
        asyncio.run(again())
        assert (reads(), reads()) == (3, 0), again.__name__
    with mock.patch.object(weather.i18n, "current", lambda: "xx"):
        assert reads() == 3, "another language"
    reads()
    often.host.state.clear()
    assert (reads(), reads()) == (2, 0), "a PC that leaves the server's pages has no forecast to show"
    answers[weather.AIR] = {}
    assert (reads(300), reads()) == (2, 2), "without the air quality, the next press tries again"
print("weather: ok")
