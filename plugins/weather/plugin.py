import math
import time
from datetime import datetime, timezone

from aiohttp import web

from dashhub.core import i18n
from dashhub.stream_deck import keyart
from dashhub.api import Plugin, field

GEOCODE = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST = "https://api.open-meteo.com/v1/forecast"
AIR = "https://air-quality-api.open-meteo.com/v1/air-quality"
CURRENT = ("temperature_2m,apparent_temperature,weather_code,is_day,relative_humidity_2m,dew_point_2m,precipitation,cloud_cover,"
           "pressure_msl,wind_speed_10m,wind_direction_10m,wind_gusts_10m,visibility,uv_index")
HOURLY = "temperature_2m,weather_code,is_day,precipitation_probability,precipitation"
DAILY = ("weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max,precipitation_sum,uv_index_max,"
         "wind_speed_10m_max,sunrise,sunset,daylight_duration")
POLLEN = ("alder", "birch", "grass", "mugwort", "olive", "ragweed")
AIR_CURRENT = "european_aqi,us_aqi,pm2_5,pm10,ozone,nitrogen_dioxide," + ",".join(f"{k}_pollen" for k in POLLEN)
CODES = [
    ((0,), "weather.clear_sky", "sun"), ((1, 2), "weather.partly_cloudy", "cloud-sun"), ((3,), "weather.overcast", "cloud"),
    ((45, 48), "weather.fog", "fog"), ((51, 53, 55, 56, 57), "weather.drizzle", "rain"),
    ((61, 63, 65, 66, 67, 80, 81, 82), "weather.rain", "rain"), ((71, 73, 75, 77, 85, 86), "weather.snow", "snow"),
    ((95, 96, 99), "weather.thunderstorm", "bolt"),
]
METRICS = [["feels", "weather.feels_like"], ["humidity", "weather.humidity"], ["wind", "weather.wind"], ["gusts", "weather.gusts"],
           ["pressure", "weather.pressure"], ["uv", "weather.uv_index"], ["visibility", "weather.visibility"],
           ["dew", "weather.dew_point"], ["clouds", "weather.cloud_cover"], ["precip", "weather.precipitation"]]
DECK_METRICS = {"feels": ("thermometer", "feels", "°"), "humidity": ("drop", "humidity", "%"), "wind": ("windy", "wind", "wind"),
                "gusts": ("windy", "gusts", "wind"), "pressure": ("speed", "pressure", "hPa"), "uv": ("sun", "uv", ""),
                "visibility": ("eye", "visibility", "distance"), "dew": ("drop", "dew", "°"), "clouds": ("cloud", "clouds", "%"),
                "precip": ("rain", "precip", "rain")}
CARDINALS = ("N", "NE", "E", "SE", "S", "SW", "W", "NW")
AQI = {"eu": (100, ((20, "good"), (40, "fair"), (60, "moderate"), (80, "poor"), (100, "very_poor"), (math.inf, "extremely_poor"))),
       "us": (300, ((51, "good"), (101, "moderate"), (151, "sensitive"), (201, "unhealthy"), (301, "very_unhealthy"), (math.inf, "hazardous")))}
MOON = ("new", "waxing_crescent", "first_quarter", "waxing_gibbous", "full", "waning_gibbous", "last_quarter", "waning_crescent")
EXPAND = field("expand", "weather.open_the_forecast_on_tap", kind="bool", default=True)


def widget(type, label, icon, w, h, *fields):
    return dict(type=f"weather.{type}", may=[], label=label, icon=icon, w=w, h=h, keywords=["météo", "meteo", "weather", "température", "temperature", "pluie", "rain", "vent", "wind", "ciel", "soleil"], fields=[*fields, EXPAND])


class Weather(Plugin):
    id = "weather"
    keywords = ["Open-Meteo"]
    scope = "network"
    name = "weather.weather"
    icon = "cloud-sun"
    description = "weather.temperature_and_conditions_for_your_city"
    interval = 900
    read_at = 0
    settings = [field("city", "weather.city", kind="remote", url="/p/weather/cities?q={query}", custom=True, default="Paris", quick=True,
                      help="weather.city_help"),
                field("unit", "weather.unit", kind="select", default="celsius", quick=True,
                      choices=[["celsius", "weather.celsius"], ["fahrenheit", "weather.fahrenheit"]])]
    widgets = [
        widget("now", "weather.weather", "cloud-sun", 4, 2),
        widget("hours", "weather.next_hours", "clock", 8, 2,
               field("rain", "weather.show_the_chance_of_rain", kind="bool", default=True)),
        widget("days", "weather.week", "list", 4, 4),
        widget("details", "weather.details", "thermometer", 4, 4,
               field("metrics", "weather.shown", kind="multi", default=["feels", "humidity", "wind", "uv", "pressure", "visibility"],
                     choices=METRICS)),
        widget("wind", "weather.wind", "windy", 2, 2),
        widget("sun", "weather.sunrise_and_sunset", "sun", 4, 2),
        widget("moon", "weather.moon", "moon", 2, 2),
        widget("rain", "weather.rain_soon", "rain", 4, 2),
        widget("air", "weather.air_quality", "leaf", 4, 2,
               field("index", "weather.index", kind="select", default="eu",
                     choices=[["eu", "weather.european_index"], ["us", "weather.us_index"]]),
               field("pollen", "weather.show_pollen", kind="bool", default=True)),
        widget("place", "weather.location", "map-pin", 4, 2),
    ]

    stream_deck_support = {f"weather.{kind}": "simple" for kind in ("now", "hours", "days", "details", "wind", "sun", "moon", "rain", "air", "place")}

    async def start(self):
        self.place = None
        self.missing = None

    async def configure(self):
        self.place = None
        self.missing = None

    def routes(self):
        return [("GET", "cities", self._cities_route)]

    async def _cities_route(self, req):
        # Only the owner's editor searches: any other screen or linked PC could make this machine query the geocoder at will.
        if req.get("role") != "admin":
            raise web.HTTPForbidden()
        q = req.query.get("q", "").strip()[:100]
        if not q:
            return web.json_response([])
        async with self.http.get(GEOCODE, params={"name": q, "count": 8, "language": i18n.current()}) as r:
            found = (await r.json()).get("results") or []
        return web.json_response([{"value": label(c), "label": label(c), "icon": "map-pin"} for c in found])

    def status(self):
        if not (self.config.get("city") or "").strip():
            return "warn", self.t("weather.enter_a_city_to_turn_on")
        if self.missing:
            return "error", self.t("weather.city_not_found_status", city=self.missing), "city"
        return ("error", self.t("weather.error_error", error=self.error)) if self.error else None

    async def poll(self):
        age = time.time() - self.read_at
        # Each press and each new screen asks for a poll. start() and configure() forget the place, so after them it always reads.
        if self.place and self.place["lang"] == i18n.current() and self.host.state.get(self.id) and 0 <= age < 300:
            self.interval = Weather.interval - age
            return None
        self.interval, self.read_at = Weather.interval, 0
        try:
            return await self._forecast()
        except Exception:
            # Before a first forecast the widgets would ask for a city, which is already there.
            if not self.host.state.get(self.id):
                self.publish({"unread": True})
            raise

    async def _forecast(self):
        city = (self.config.get("city") or "").strip()
        if not city:
            return {}
        lang = i18n.current()
        if self.place is None or self.place.get("lang") != lang:
            name, *rest = [p.strip() for p in city.split(",")]
            async with self.http.get(GEOCODE, params={"name": name, "count": 10 if rest else 1, "language": lang}) as r:
                results = (await r.json()).get("results") or []
            if not results:
                self.missing = city
                return {"missing": city}
            self.missing = None
            best = next((c for c in results if label(c) == city), results[0])
            self.place = {**best, "lang": lang}
        imperial = self.config.get("unit") == "fahrenheit"
        where = {"latitude": self.place["latitude"], "longitude": self.place["longitude"], "timezone": "auto"}
        params = {**where, "forecast_hours": 24, "forecast_days": 7, "forecast_minutely_15": 8,
                  "current": CURRENT, "hourly": HOURLY, "daily": DAILY, "minutely_15": "precipitation",
                  "temperature_unit": "fahrenheit" if imperial else "celsius",
                  "wind_speed_unit": "mph" if imperial else "kmh", "precipitation_unit": "inch" if imperial else "mm"}
        async with self.http.get(FORECAST, params=params) as r:
            data = await r.json()
        try:
            async with self.http.get(AIR, params={**where, "current": AIR_CURRENT}) as r:
                air = (await r.json()).get("current")
        except Exception:
            air = None
        found = shape(data, air, self.place, imperial, self.t)
        if air:
            self.read_at = time.time()
        return found


    def stream_deck(self, w, wide, high):
        x = self.host.state.get("weather") or {}
        if x.get("temp") is None:
            return keyart.away("cloud-sun")
        kind, keys, units = w.get("type", "").partition(".")[2], wide * high, x.get("units") or {}
        if kind == "now":
            head = keyart.big(f"{x['temp']}°", x.get("city") or "", icon=x.get("icon"), foot=f"{x.get('low')}° / {x.get('high')}°")
            if keys == 1:
                return {"faces": [head]}
            more = keyart.say(x.get("condition") or "", 1) + [self._deck_metric(x, "feels"), self._deck_metric(x, "humidity"), self._deck_metric(x, "wind")]
            return {"faces": [{"t": "icon", "icon": x.get("icon") or "cloud", "foot": x.get("city") or ""},
                              keyart.big(f"{x['temp']}°", foot=f"{x.get('low')}° / {x.get('high')}°")] + more[:keys - 2]}
        if kind == "hours":
            return {"faces": [keyart.big(f"{h['temp']}°", self.t("weather.now") if i == 0 else hm(h["time"]), icon=h["icon"],
                                         foot=self.t("weather.n", n=h["rain"]) if w.get("rain") is not False and h.get("rain") is not None else "")
                              for i, h in enumerate((x.get("hours") or [])[:keys])]}
        if kind == "days":
            return {"faces": [keyart.big(f"{d['high']}°", self.t("weather.today") if i == 0 else str(int(d["date"][8:10])), icon=d["icon"], foot=f"{d['low']}°")
                              for i, d in enumerate((x.get("days") or [])[:keys])]}
        if kind == "details":
            names = [m for m in (w.get("metrics") or ["feels", "humidity", "wind", "uv", "pressure", "visibility"]) if m in DECK_METRICS]
            return {"faces": [self._deck_metric(x, m) for m in names[:keys]]}
        if kind == "wind":
            towards = self.t(f"weather.dir_{CARDINALS[round((x.get('wind_dir') or 0) % 360 / 45) % 8]}")
            return {"faces": [keyart.big(str(x.get("wind")), towards, icon="windy", foot=units.get("wind") or ""), self._deck_metric(x, "gusts")][:keys]}
        if kind == "sun":
            return self._deck_sun(x, keys)
        if kind == "moon":
            return self._deck_moon(x, keys)
        if kind == "rain":
            soon = [keyart.number(s.get("mm")) for s in x.get("soon") or []]
            wet = [mm >= 0.1 for mm in soon]
            change = next((i for i, v in enumerate(wet) if v != (wet[0] if wet else False)), None)
            text = hm(x["soon"][change]["time"]) if change is not None else keyart.fmt(sum(soon), unit=units.get("rain") or "")
            bars = {"t": "bars", "values": soon or [0]}
            head = keyart.big(text, icon="rain" if any(wet) else "cloud")
            return {"faces": [{**head, "mini": bars}]} if keys == 1 else {"faces": [head], "body": bars}
        if kind == "air":
            return self._deck_air(x, w, keys)
        p = x.get("place") or {}
        here = clock_at(time.time() + keyart.number(p.get("offset")))
        faces = [keyart.big(here, p.get("name") or x.get("city") or "", icon="map-pin")] + keyart.say(p.get("country") or "", 1)
        if p.get("elevation") is not None:
            faces.append(keyart.big(str(p["elevation"]), icon="flag", foot=units.get("height") or ""))
        return {"faces": faces[:keys]}

    def _deck_metric(self, x, name):
        icon, key, unit = DECK_METRICS[name]
        value, units = x.get(key), x.get("units") or {}
        text = "…" if value is None else f"{value}°" if unit == "°" else keyart.fmt(value, "full")
        label = [m[1] for m in METRICS if m[0] == name][0]
        return keyart.big(text, self.t(label), icon=icon, foot="" if unit == "°" else units.get(unit, unit))

    def _deck_sun(self, x, keys):
        sky, offset = x.get("sky") or {}, keyart.number((x.get("place") or {}).get("offset"))
        rise, down, now = sky.get("rise"), sky.get("set"), time.time()
        if not rise or not down:
            return keyart.away("sun")
        at = lambda ts: clock_at(ts + offset)
        up = rise <= now < down
        if keys == 1:
            nxt = down if up else rise if now < rise else sky.get("next_rise") or rise
            return {"faces": [keyart.big(at(nxt), icon="moon" if up else "sun", **({"bar": keyart.part((now - rise) / (down - rise))} if up else {}))]}
        light = sky.get("daylight") or down - rise
        return {"faces": [keyart.big(at(rise), icon="sun"), keyart.big(at(down), icon="moon"),
                          keyart.big(f"{int(light // 3600)}:{int(light % 3600 // 60):02}", icon="clock", bar=keyart.part((now - rise) / (down - rise)))][:keys]}

    def _deck_moon(self, x, keys):
        p = ((time.time() - 947182440) / 86400 / 29.530588853) % 1
        lit, name = (1 - math.cos(2 * math.pi * p)) / 2, MOON[round(p * 8) % 8]
        days = round((0.5 - p) % 1 * 29.530588853)
        ring = {"t": "ring", "ratio": keyart.part(lit), "icon": "moon", "foot": f"{round(lit * 100)} %"}
        later = [] if name == "full" else keyart.say(self.t("weather.full_moon_tomorrow") if days <= 1 else self.t("weather.full_moon_in_n_days", n=days), 1)
        return {"faces": ([ring] + keyart.say(self.t(f"weather.moon_{name}"), 1) + later)[:keys]}

    def _deck_air(self, x, w, keys):
        air = x.get("air")
        if not air:
            return keyart.away("leaf")
        scale = "us" if w.get("index") == "us" else "eu"
        top, steps = AQI[scale]
        value = keyart.number(air.get(scale))
        rank = next(i for i, (below, _) in enumerate(steps) if value < below)
        ring = {"t": "ring", "ratio": keyart.part(value / top), "text": str(round(value)), "foot": self.t(f"weather.aqi_{steps[rank][1]}"), "alert": rank >= 3}
        parts = [keyart.big(keyart.fmt(air.get(k)) if air.get(k) is not None else "…", label) for k, label in (("pm2_5", "PM2.5"), ("pm10", "PM10"), ("ozone", "O₃"), ("no2", "NO₂"))]
        pollen = sorted(((v, k) for k, v in (air.get("pollen") or {}).items() if v >= 1), reverse=True) if w.get("pollen") is not False else []
        parts += [keyart.big(keyart.fmt(v), self.t(f"weather.pollen_{k}"), icon="leaf") for v, k in pollen]
        return {"faces": ([ring] + parts)[:keys]}

def hm(text):
    return i18n.hour_minute(int(text[:2]), int(text[3:5]))


def clock_at(ts):
    at = time.gmtime(ts)
    return i18n.hour_minute(at.tm_hour, at.tm_min)


def label(place):
    return ", ".join(dict.fromkeys(p for p in (place.get("name"), place.get("admin1"), place.get("country")) if p))


def look(t, code, is_day=True):
    label, icon = next(((l, i) for codes, l, i in CODES if code in codes), ("", "cloud"))
    return t(label), ("moon" if icon in ("sun", "cloud-sun") and not is_day else icon)


def num(value, digits=0):
    return None if value is None else round(value, digits) if digits else round(value)


def stamp(iso, offset):
    return int(datetime.fromisoformat(iso).replace(tzinfo=timezone.utc).timestamp()) - offset if iso else None


def shape(data, air, place, imperial, t):
    now, day = data["current"], data["daily"]
    offset = data.get("utc_offset_seconds") or 0
    count = len(day.get("time", []))
    column = lambda key: day.get(key) or [None] * count
    hourly = data.get("hourly") or {}
    hour_count = len(hourly.get("time", []))
    hours = [{"time": at[11:16], "temp": round(temp), "icon": look(t, code, lit)[1], "rain": rain, "mm": num(mm, 1)}
             for at, temp, code, lit, rain, mm in zip(
                 hourly.get("time", []), hourly.get("temperature_2m", []), hourly.get("weather_code", []), hourly.get("is_day", []),
                 hourly.get("precipitation_probability") or [None] * hour_count, hourly.get("precipitation") or [None] * hour_count)]
    days = [{"date": d, "high": round(hi), "low": round(lo), "icon": look(t, code)[1], "condition": look(t, code)[0], "rain": rain,
             "mm": num(mm, 1), "uv": num(uv, 1), "wind": num(wind), "rise": (rise or "")[11:16], "set": (down or "")[11:16]}
            for d, code, hi, lo, rain, mm, uv, wind, rise, down in zip(
                day.get("time", []), day.get("weather_code", []), day["temperature_2m_max"], day["temperature_2m_min"],
                column("precipitation_probability_max"), column("precipitation_sum"), column("uv_index_max"),
                column("wind_speed_10m_max"), column("sunrise"), column("sunset"))]
    minutely = data.get("minutely_15") or {}
    label, icon = look(t, now["weather_code"], now["is_day"])
    visibility = now.get("visibility")
    elevation = data.get("elevation") if data.get("elevation") is not None else place.get("elevation")
    pollen = {k: num((air or {}).get(f"{k}_pollen"), 1) for k in POLLEN}
    return {
        "hours": hours, "days": days, "city": place["name"], "temp": round(now["temperature_2m"]), "feels": round(now["apparent_temperature"]),
        "condition": label, "icon": icon, "high": round(day["temperature_2m_max"][0]), "low": round(day["temperature_2m_min"][0]),
        "is_day": bool(now["is_day"]),
        "humidity": num(now.get("relative_humidity_2m")), "dew": num(now.get("dew_point_2m")), "clouds": num(now.get("cloud_cover")),
        "pressure": num(now.get("pressure_msl")), "wind": num(now.get("wind_speed_10m")), "wind_dir": num(now.get("wind_direction_10m")),
        "gusts": num(now.get("wind_gusts_10m")), "uv": num(now.get("uv_index"), 1), "precip": num(now.get("precipitation"), 1),
        "visibility": None if visibility is None else num(visibility / (1609.34 if imperial else 1000), 1),
        "units": {"wind": "mph" if imperial else "km/h", "rain": "in" if imperial else "mm", "distance": "mi" if imperial else "km",
                  "height": "ft" if imperial else "m"},
        "sky": {"rise": stamp(column("sunrise")[0], offset), "set": stamp(column("sunset")[0], offset),
                "next_rise": stamp(column("sunrise")[1], offset) if count > 1 else None, "daylight": num(column("daylight_duration")[0])},
        "soon": [{"time": at[11:16], "mm": num(mm or 0, 2)} for at, mm in zip(minutely.get("time", []), minutely.get("precipitation", []))],
        "air": None if not air or air.get("european_aqi") is None else {
            "eu": num(air.get("european_aqi")), "us": num(air.get("us_aqi")), "pm2_5": num(air.get("pm2_5"), 1),
            "pm10": num(air.get("pm10"), 1), "ozone": num(air.get("ozone")), "no2": num(air.get("nitrogen_dioxide")),
            "pollen": {k: v for k, v in pollen.items() if v is not None}},
        "place": {"name": place["name"], "region": place.get("admin1") or "", "country": place.get("country") or "",
                  "code": (place.get("country_code") or "").upper(), "lat": num(place.get("latitude"), 3),
                  "lon": num(place.get("longitude"), 3),
                  "elevation": None if elevation is None else num(elevation * (3.28084 if imperial else 1)),
                  "timezone": data.get("timezone") or place.get("timezone") or "", "offset": offset,
                  "population": place.get("population")},
    }
