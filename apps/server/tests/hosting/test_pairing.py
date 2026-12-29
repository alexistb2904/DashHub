import asyncio
import os
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

SERVER = Path(__file__).resolve().parents[2]
os.environ["DASHHUB_DATA"] = tempfile.mkdtemp()
sys.path.insert(0, str(SERVER))

from dashhub.hosting import permissions, pki  # noqa: E402
from dashhub.hosting.link_client import LinkClient, parse_link  # noqa: E402
from dashhub.hosting.link_server import LinkHub  # noqa: E402
from dashhub.hosting.offer_checks import clean_catalog  # noqa: E402


def test_pki(folder):
    authority = pki.Authority(folder / "pki", ["192.168.1.50", "dashhub.home"])
    authority.ensure()
    fp = authority.ca_fingerprint()
    assert len(fp) == 64
    assert oct((folder / "pki" / "ca.key").stat().st_mode & 0o777) == "0o600" or sys.platform == "win32"
    key, key_pem = pki.new_key()
    cert, cert_fp = authority.sign_request(pki.certificate_request(key, "PC Bureau"), "abcd1234")
    assert pki.pem_fingerprint(cert) == cert_fp
    authority.ensure()
    assert authority.ca_fingerprint() == fp, "the authority survives a restart"
    other = pki.Authority(folder / "other").ensure() or pki.Authority(folder / "other")
    assert other.ca_fingerprint() != fp
    found = parse_link(f"https://192.168.1.50:8771/link#ca={fp}&code=ABCD-EFGH")
    assert found == {"server": "https://192.168.1.50:8771", "ca": fp, "code": "ABCD-EFGH"}
    for bad in ("http://x/link#ca=" + fp + "&code=A", "https://x/link#code=A", f"https://x/link#ca={fp[:-1]}&code=A"):
        try:
            parse_link(bad)
            raise AssertionError(bad)
        except ValueError:
            pass
    hub = SimpleNamespace(clients={}, codes={}, sockets={}, authority=authority, save=lambda: None, _note=lambda *a: None)
    for name in ("new_code", "take_code"):
        setattr(hub, name, getattr(LinkHub, name).__get__(hub))
    code, _ = hub.new_code({"edit": True})
    cid, _ = LinkHub.pair(hub, code, "PC Bureau", "Windows", pki.certificate_request(key, "PC Bureau"))
    hub.clients[cid]["grants"]["edit"] = False
    old_fp = hub.clients[cid]["fingerprint"]
    code, _ = hub.new_code(None, cid)
    again, _ = LinkHub.pair(hub, code, "Other name", "Windows", pki.certificate_request(pki.new_key()[0], "PC Bureau"))
    assert again == cid and len(hub.clients) == 1, "linking again keeps the PC's id, so its tiles keep working"
    assert hub.clients[cid]["fingerprint"] != old_fp and hub.clients[cid]["name"] == "PC Bureau"
    assert hub.clients[cid]["grants"]["edit"] is False, "and its rights stay as they were"
    code, _ = hub.new_code(hub.clients[cid]["grants"], cid)
    del hub.clients[cid]
    back, _ = LinkHub.pair(hub, code, "PC Bureau", "Windows", pki.certificate_request(key, "PC Bureau"))
    assert back == cid and hub.clients[cid]["grants"]["edit"] is False, "unlinked on the PC first, it comes back under its id"
    try:
        LinkHub.pair(hub, code, "PC", "Windows", pki.certificate_request(key, "PC"))
        raise AssertionError("a code works once")
    except PermissionError:
        pass
    catalog = clean_catalog([{"id": "windows.command", "label": "x"}, {"id": "windows.media", "label": "Media", "fields": [{"key": "what"}]},
                             {"id": "bad"}, {"id": "link.power", "right": "shutdown", "label": "Power"}])
    assert [c["id"] for c in catalog] == ["windows.media", "link.power"], catalog


async def test_client_checks():
    ran = []

    async def media(what="play"):
        ran.append(("media", what))

    async def command(cmd="", admin=False):
        ran.append(("command", cmd))

    class FakeHost:
        actions = {"windows.media": ({"fields": [{"key": "what"}], "label": "m"}, media),
                   "windows.command": ({"fields": [{"key": "cmd"}, {"key": "admin"}], "label": "c"}, command)}
        plugins, state, clients = {}, {}, set()
        notes = []

        async def run(self, actions):
            out = {"client": [], "errors": []}
            for a in actions:
                meta, fn = self.actions[a["do"]]
                await fn(**{f["key"]: a[f["key"]] for f in meta["fields"] if f["key"] in a})
            return out

        def notify(self, *args, **kwargs):
            self.notes.append(args)

        def kick(self, *_):
            pass

        def observe_state(self, *_):
            return lambda: None

    client = LinkClient(FakeHost(), {"port": 1})
    client.save = lambda: None
    client.config["permissions"] = permissions.PRESETS["none"]
    out = await client.handle("windows.media", {"what": "play"})
    assert out["refused"] and not ran
    client.config["permissions"] = permissions.PRESETS["recommended"]
    out = await client.handle("windows.media", {"what": "play"})
    assert not out.get("refused") and ran == [("media", "play")]
    assert (await client.handle("windows.command", {"cmd": "rm -rf /"}))["refused"], "no free command line"
    assert (await client.handle("link.command", {"name": "backup"}))["refused"], "commands are off by default"
    client.config["permissions"] = {**permissions.PRESETS["recommended"], "commands": True}
    client.config["commands"] = [{"name": "backup", "cmd": "echo backup"}]
    assert (await client.handle("link.command", {"name": "unknown"}))["errors"]
    assert not (await client.handle("link.command", {"name": "backup"}))["errors"] and ran[-1] == ("command", "echo backup")
    assert (await client.handle("link.power", {"what": "shutdown"}))["refused"], "shutdown is off by default"
    client.config["permissions"] = {**client.config["permissions"], "shutdown": True}
    out = await client.handle("link.power", {"what": "shutdown", "delay": "30"})
    assert not out["errors"] and client.pending["what"] == "shutdown" and client.pending["delay"] == 30
    assert client.cancel_power(by="pc") and client.pending is None
    await asyncio.sleep(0)
    assert client.recent[0]["result"] == "cancelled_pc"
    client.config["permissions"] = permissions.PRESETS["recommended"]
    out = await client.handle("link.power", {"what": "hibernate", "delay": "30"})
    assert not out["errors"] and client.pending["what"] == "sleep", "hibernate is checked and run as sleep, never as shutdown"
    client.cancel_power(by="pc")
    for url in ("/api/admin/settings", "/p/hue/../../api/admin/settings", "/p/hue/%2e%2e/%2e%2e/api/admin/settings", "/p/hue/..%2f..%2fapi"):
        assert await client._choices(url) is None, url


async def main():
    await test_client_checks()
    with tempfile.TemporaryDirectory(prefix="dashhub-hosting-") as tmp:
        base = Path(tmp)
        test_pki(base)
    print("pairing: ok")


if __name__ == "__main__":
    asyncio.run(main())
