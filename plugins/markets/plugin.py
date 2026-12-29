import asyncio
import re
import time

import aiohttp
from aiohttp import web

from dashhub.core import i18n
from dashhub.stream_deck import keyart
from dashhub.api import Plugin, field, preset

COINGECKO = "https://api.coingecko.com/api/v3"
TWELVE = "https://api.twelvedata.com"
HEADERS = {"User-Agent": "DashHub markets", "Accept": "application/json"}
EVERY = {"crypto": 120, "stock": 900}
CLOSED_EVERY = 3600
SOURCES = {"crypto": "CoinGecko", "stock": "Twelve Data"}
# The keyless CoinGecko API allows a few calls a minute and Twelve Data's free plan 8: space them out, and back off on a 429.
GAP = 2.5
BACKOFF = 300
SEARCH_KEEP = 600
CURRENCIES = ("usd", "eur", "gbp", "chf", "jpy", "cad", "aud", "cny", "inr", "krw", "brl")
COIN = re.compile(r"[a-z0-9][a-z0-9-]{0,79}")
TICKER = re.compile(r"[A-Z0-9][A-Z0-9./-]{0,19}")
BITCOIN = {"value": "crypto:bitcoin", "label": "Bitcoin (BTC)"}
ETHER = {"value": "crypto:ethereum", "label": "Ethereum (ETH)"}


class Busy(Exception):
    pass


def parse(value):
    kind, _, ident = str(value or "").partition(":")
    if (kind == "crypto" and COIN.fullmatch(ident)) or (kind == "stock" and TICKER.fullmatch(ident)):
        return kind, ident, f"{kind}_{re.sub(r'[^a-z0-9-]', '-', ident.lower())}"
    return None


def number(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def hours(prices, end):
    return [{"time": time.strftime("%H:%M", time.localtime(end - 3600 * (len(prices) - 1 - i))), "price": p}
            for i, p in enumerate(prices) if isinstance(p, (int, float))]


class Markets(Plugin):
    id = "markets"
    keywords = ["Bitcoin", "Ethereum", "CoinGecko", "Twelve Data"]
    name = "markets.name"
    description = "markets.description"
    icon = "coin"
    scope = "network"
    on_demand = True
    interval = 60
    stream_deck_support = {"markets.watch": "simple"}
    settings = [
        field("currency", "markets.currency", kind="select", default="usd", choices=[[c, c.upper()] for c in CURRENCIES], quick=True,
              help="markets.currency_help"),
        field("stock_key", "markets.stock_key", kind="secret", quick=True, help="markets.stock_key_help"),
    ]
    widgets = [dict(type="markets.watch", may=[], label="markets.watch", icon="coin", w=4, h=2, fields=[
        field("assets", "markets.assets", kind="remote", multi=True, url="/p/markets/search?q={query}", default=[BITCOIN],
              help="markets.assets_help"),
    ])]
    presets = [preset("markets.crypto_prices", "coin", "markets.watch", w=4, h=4, assets=[BITCOIN, ETHER])]

    async def start(self):
        self.assets, self.found, self.problem = {}, {}, None
        self.due, self.asked = {"crypto": 0, "stock": 0}, {"crypto": (), "stock": ()}
        self.paused, self.last = {"crypto": 0, "stock": 0}, {"crypto": 0, "stock": 0}
        self.gates = {"crypto": asyncio.Lock(), "stock": asyncio.Lock()}
        self._publish()

    async def configure(self):
        self.assets, self.problem = {}, None
        self.due, self.asked = {"crypto": 0, "stock": 0}, {"crypto": (), "stock": ()}

    def status(self):
        return self.problem or self.error

    def _currency(self):
        cur = str(self.config.get("currency") or "usd").lower()
        return cur if cur in CURRENCIES else "usd"

    def _key(self):
        return str(self.config.get("stock_key") or "").strip()

    def _publish(self):
        self.publish({"assets": self.assets, "currency": self._currency(), "stocks_need_key": not self._key(), "problem": self.problem})

    def _wanted(self):
        out = {}
        for w in self.deck_widgets("watch"):
            for a in w.get("assets") or []:
                found = parse(a.get("value") if isinstance(a, dict) else a)
                if found:
                    out[found[2]] = found
        return out

    async def _get(self, api, url, **params):
        if time.time() < self.paused[api]:
            raise Busy()
        async with self.gates[api]:
            wait = self.last[api] + GAP - time.monotonic()
            if wait > 0:
                await asyncio.sleep(wait)
            self.last[api] = time.monotonic()
            auth = {"Authorization": f"apikey {self._key()}"} if api == "stock" else {}
            async with self.http.get(url, params=params, headers={**HEADERS, **auth}) as r:
                if r.status == 429:
                    self.paused[api] = time.time() + BACKOFF
                    raise Busy()
                r.raise_for_status()
                data = await r.json(content_type=None)
        if isinstance(data, dict) and data.get("status") == "error":
            if data.get("code") == 429:
                self.paused[api] = time.time() + BACKOFF
                raise Busy()
            raise PermissionError() if data.get("code") in (401, 403) else ValueError()
        return data

    async def poll(self):
        wanted, now = self._wanted(), time.time()
        for kind, fetch in (("crypto", self._crypto), ("stock", self._stocks)):
            ids = tuple(sorted(i for k, i, _ in wanted.values() if k == kind))
            if not ids or (now < self.due[kind] and ids == self.asked[kind]) or (kind == "stock" and not self._key()):
                continue
            try:
                wait = await fetch(ids)
                self.problem = None
                self.due[kind], self.asked[kind] = now + (wait or EVERY[kind]), ids
            except Busy:
                self.problem = self.t("markets.slow_down")
            except PermissionError:
                self.problem = self.t("markets.key_refused")
                self.due[kind], self.asked[kind] = now + EVERY[kind], ids
            except (aiohttp.ClientError, asyncio.TimeoutError, ValueError, KeyError, TypeError, AttributeError):
                self.problem = self.t("markets.unreachable", name=SOURCES[kind])
        self.assets = {k: v for k, v in self.assets.items() if k in wanted}
        self._publish()

    async def _crypto(self, ids):
        cur = self._currency()
        rows = await self._get("crypto", f"{COINGECKO}/coins/markets", vs_currency=cur, ids=",".join(ids), sparkline="true",
                               price_change_percentage="24h")
        now = time.time()
        for c in rows:
            found = parse(f"crypto:{c.get('id')}")
            if not found:
                continue
            prices = ((c.get("sparkline_in_7d") or {}).get("price") or [])[-25:]
            self.assets[found[2]] = {"value": f"crypto:{c['id']}", "kind": "crypto", "name": str(c.get("name") or c["id"]),
                                     "symbol": str(c.get("symbol") or "").upper(), "price": number(c.get("current_price")),
                                     "change": number(c.get("price_change_percentage_24h")), "currency": cur.upper(),
                                     "chart": hours(prices, now), "updated": now}

    async def _stocks(self, symbols):
        joined = ",".join(symbols)
        quotes = await self._get("stock", f"{TWELVE}/quote", symbol=joined)
        series = await self._get("stock", f"{TWELVE}/time_series", symbol=joined, interval="1h", outputsize="24")
        if len(symbols) == 1:
            quotes, series = {symbols[0]: quotes}, {symbols[0]: series}
        now = time.time()
        for symbol in symbols:
            q, s = quotes.get(symbol) or {}, series.get(symbol) or {}
            if q.get("status") == "error" or number(q.get("close")) is None:
                continue
            closes = [number(v.get("close")) for v in reversed(s.get("values") or []) if isinstance(v, dict)]
            chart = [{"time": str(v.get("datetime", ""))[11:16], "price": c} for v, c in zip(reversed(s.get("values") or []), closes) if c is not None]
            self.assets[parse(f"stock:{symbol}")[2]] = {
                "value": f"stock:{symbol}", "kind": "stock", "name": str(q.get("name") or symbol), "symbol": symbol,
                "price": number(q.get("close")), "change": number(q.get("percent_change")), "currency": str(q.get("currency") or "").upper(),
                "chart": chart, "open": bool(q.get("is_market_open")), "updated": now}
        return None if any(self.assets.get(parse(f"stock:{s}")[2], {}).get("open") for s in symbols) else CLOSED_EVERY

    def stream_deck(self, w, wide, high):
        assets = {a["value"]: a for a in ((self.host.state.get("markets") or {}).get("assets") or {}).values()}

        def face(value):
            a = assets.get(value)
            if not a or a["price"] is None:
                return keyart.big("…", value.partition(":")[2].upper(), off=True)
            price, change = a["price"], a["change"]
            if abs(price) >= 1:
                text = keyart.fmt(round(price) if abs(price) >= 1000 else price, "full")
            else:
                text = f"{price:.4g}".replace(".", "," if i18n.current() in keyart.COMMA else ".")
            if change is None:
                return keyart.big(text, a["symbol"])
            return keyart.big(text, a["symbol"], foot=f"{'+' if change >= 0 else ''}{keyart.fmt(change, 'percent')}", tone="up" if change >= 0 else "down")

        picks = [str((p.get("value") if isinstance(p, dict) else p) or "") for p in w.get("assets") or []]
        faces = [face(value) for value in picks if value]
        return {"faces": faces, "more": True} if faces else keyart.away("coin")

    def routes(self):
        return [("GET", "search", self._search)]

    async def _search(self, req):
        q = req.query.get("q", "").strip()[:40]
        if not q:
            return web.json_response([])
        cache = (q.lower(), bool(self._key()))
        hit = self.found.get(cache)
        if hit and time.time() - hit[0] < SEARCH_KEEP:
            return web.json_response(hit[1])
        out = []
        try:
            coins = (await self._get("crypto", f"{COINGECKO}/search", query=q)).get("coins") or []
            out += [{"value": f"crypto:{c['id']}", "label": f"{c.get('name') or c['id']} ({str(c.get('symbol') or '').upper()})",
                     "icon": "coin", "group": self.t("markets.crypto")} for c in coins[:10] if parse(f"crypto:{c.get('id')}")]
        except (Busy, aiohttp.ClientError, asyncio.TimeoutError, ValueError, PermissionError, AttributeError):
            pass
        if self._key():
            try:
                rows = (await self._get("stock", f"{TWELVE}/symbol_search", symbol=q, outputsize="20")).get("data") or []
                seen = set()
                for x in rows:
                    symbol = str(x.get("symbol") or "")
                    if TICKER.fullmatch(symbol) and symbol not in seen and len(seen) < 10:
                        seen.add(symbol)
                        out.append({"value": f"stock:{symbol}", "label": f"{x.get('instrument_name') or symbol} ({' · '.join(filter(None, (symbol, x.get('exchange'))))})",
                                    "icon": "chart", "group": self.t("markets.stocks")})
            except (Busy, aiohttp.ClientError, asyncio.TimeoutError, ValueError, PermissionError, AttributeError):
                pass
        if out:
            self.found[cache] = (time.time(), out)
            while len(self.found) > 200:
                self.found.pop(next(iter(self.found)))
        return web.json_response(out)
