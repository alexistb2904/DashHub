import hmac
import secrets

from aiohttp import web

from dashhub.api import Plugin, field
from dashhub.ai.deck_tools import GUIDE, LEVELS, TOOLS, DeckTools

LOCAL = {"127.0.0.1", "::1"}
VERSIONS = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")


class Mcp(DeckTools, Plugin):
    id = "mcp"
    keywords = ["Claude", "Cursor"]
    opt_in = True
    name = "mcp.name"
    description = "mcp.description"
    icon = "sparkle"
    settings = [field("access", "mcp.what_it_may_do", kind="select", default="full", help="mcp.what_it_may_do_help", choices=[
        ["read", "mcp.only_look"], ["use", "mcp.look_and_use_the_deck"], ["full", "mcp.use_and_change_the_deck"]])]

    async def start(self):
        file = self.data_dir / "mcp.key"
        if not file.exists():
            file.write_text(secrets.token_urlsafe(24), "utf-8")
        self.key, self.undone, self.saved = file.read_text("utf-8").strip(), [], None

    def status(self):
        return self.t("mcp.add_this_address_to_your_ai_app", url=f"http://127.0.0.1:{self.host.settings['port']}/p/mcp/rpc?key={self.key}")

    def routes(self):
        return [("POST", "rpc", self._rpc), ("GET", "rpc", self._no_stream), ("DELETE", "rpc", self._no_stream)]

    async def _no_stream(self, req):
        raise web.HTTPMethodNotAllowed(req.method, ["POST"])

    def _level(self):
        access = self.config.get("access")
        return LEVELS.index(access) if access in LEVELS else 2

    async def _rpc(self, req):
        # An AI app on this PC that was given the address: never another device, never a web page open in a browser.
        given = req.query.get("key") or req.headers.get("Authorization", "").removeprefix("Bearer ").strip()
        if req.remote not in LOCAL or req.headers.get("Origin") or not hmac.compare_digest(given.encode(), self.key.encode()):
            raise web.HTTPForbidden()
        try:
            msg = await req.json()
        except ValueError:
            return web.json_response({"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}}, status=400)
        if not isinstance(msg, dict) or "id" not in msg or "method" not in msg:
            return web.Response(status=202)
        method, params = msg["method"], msg.get("params") if isinstance(msg.get("params"), dict) else {}
        if method == "initialize":
            asked = params.get("protocolVersion")
            result = {"protocolVersion": asked if asked in VERSIONS else VERSIONS[0], "capabilities": {"tools": {}},
                      "serverInfo": {"name": "dashhub", "version": "1"}, "instructions": GUIDE}
        elif method == "ping":
            result = {}
        elif method == "tools/list":
            result = {"tools": [spec for level, spec in TOOLS if LEVELS.index(level) <= self._level()]}
        elif method == "tools/call":
            result = await self._call(params.get("name"), params.get("arguments") if isinstance(params.get("arguments"), dict) else {})
        else:
            return web.json_response({"jsonrpc": "2.0", "id": msg["id"], "error": {"code": -32601, "message": f"Unknown method {method}"}})
        return web.json_response({"jsonrpc": "2.0", "id": msg["id"], "result": result})
