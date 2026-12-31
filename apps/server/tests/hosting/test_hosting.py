"""DashHub Server: a server without a screen, its editor, its screens and the PCs linked to it.

Starts real processes: a server and a PC in two data folders, linked over mutual TLS, and walks the whole path. Nothing
touches real hardware: power actions run with DASHHUB_LINK_DRY_POWER=1 and the Cast device is an address nobody owns."""
import asyncio
import json
import os
import sys
import tempfile
from pathlib import Path

SERVER = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(SERVER))

import aiohttp  # noqa: E402

from _processes import ECHO_EXTENSION, Process, fake_home_assistant, free_port, lan_address, until  # noqa: E402
from dashhub.dashboard.profiles import FORMAT, VERSION  # noqa: E402
from dashhub.hosting import permissions, pki  # noqa: E402


async def end_to_end(base):
    lan = lan_address()
    server_port, tls_port, pc_port = free_port(), free_port(), free_port()
    server_data, pc_data = base / "server", base / "pc"
    server_data.mkdir()
    (pc_data / "extensions" / "echo").mkdir(parents=True)
    (pc_data / "extensions" / "echo" / "plugin.py").write_text(ECHO_EXTENSION, "utf-8")
    (pc_data / "settings.json").write_text(json.dumps({"port": pc_port, "pc_ip": "127.0.0.1", "onboarded": True, "autostart": False,
                                                        "language": "en"}), "utf-8")
    server_env = {"DASHHUB_MODE": "server", "DASHHUB_PORT": str(server_port), "DASHHUB_TLS_PORT": str(tls_port), "DASHHUB_LANGUAGE": "en"}
    if lan is None:
        print("No private address on this machine: the editor is opened from 127.0.0.1 with DASHHUB_ADMIN_FROM=any.", flush=True)
        server_env["DASHHUB_ADMIN_FROM"] = "any"
    server = Process("server", server_data, server_env)
    pc = Process("pc", pc_data, {"DASHHUB_LINK_DRY_POWER": "1", "DASHHUB_MODE": ""})
    fake, ha_runner, ha_url, ha_token = await fake_home_assistant()
    source = lan or "127.0.0.1"
    target = lan or "127.0.0.1"
    http = f"http://{target}:{server_port}"
    https = f"https://{target}:{tls_port}"
    local_pc = f"http://127.0.0.1:{pc_port}"
    jar = aiohttp.CookieJar(unsafe=True)
    try:
        server.start()
        async with aiohttp.ClientSession() as anon:
            async def healthy():
                async with anon.get(f"http://127.0.0.1:{server_port}/healthz") as r:
                    return r.status == 200
            await until(healthy, 40, "the server to start")

            async def setup_code():
                return (server_data / "server" / "setup-code.txt").read_text().strip()
            code = await until(setup_code, 20, "the setup code")
        assert code in server.tail(), "the setup code is printed in the log"

        connector = aiohttp.TCPConnector(local_addr=(source, 0), ssl=False)
        async with aiohttp.ClientSession(connector=connector, cookie_jar=jar) as device:
            ca_pem = await (await device.get(f"{https}/link/ca")).text()
            pinned = pki.client_context(ca_pem)
            fp = pki.pem_fingerprint(ca_pem)
            assert fp in server.tail()

            r = await device.get(f"{http}/")
            page = await r.text()
            assert r.status == 200 and f'href="{https}/login"' in page and 'id="password"' not in page, page[:300]
            r = await device.get(f"{https}/login", ssl=pinned)
            assert r.status == 200 and 'id="code"' in await r.text()
            r = await device.get(f"{https}/login", ssl=pinned, headers={"Accept-Language": "fr-FR,fr;q=0.9"})
            assert '<html lang="fr">' in await r.text(), "before the setup, the sign-in page speaks the browser's language"
            assert r.headers["Referrer-Policy"] == "same-origin", "with no-referrer, a browser posts the sign-in form with Origin: null"

            r = await device.get(f"{http}/edit", allow_redirects=False)
            assert r.status == 302 and r.headers["Location"].startswith("https://"), r.status
            r = await device.get(f"{https}/api/admin/hosting", ssl=pinned)
            assert r.status == 401
            async with aiohttp.ClientSession() as loop_session:
                r = await loop_session.get(f"https://127.0.0.1:{tls_port}/api/admin/settings", ssl=pinned, allow_redirects=False)
                assert r.status == 401, "the server's loopback is not an admin by itself"
            r = await device.post(f"{https}/api/login", json={"code": "AAAA-BBBB-CCCC", "password": "a long password"}, ssl=pinned)
            assert r.status == 403
            r = await device.post(f"{https}/api/login", json={"code": code, "password": "a long password 1"}, ssl=pinned,
                                  headers={"X-Forwarded-For": "203.0.113.9"})
            assert r.status == 403, "nothing that came through a reverse proxy may set up or open the editor"
            r = await device.post(f"{https}/api/login", json={"code": code, "password": "a long password 1"}, ssl=pinned)
            assert r.status == 200, await r.text()
            r = await device.get(f"{https}/api/admin/hosting", ssl=pinned, headers={"Forwarded": "for=203.0.113.9"})
            assert r.status == 401, "a session does not open the editor through a reverse proxy either"
            r = await device.get(f"{https}/edit", ssl=pinned)
            assert r.status == 200 and "<html" in (await r.text()).lower()
            hosting = await (await device.get(f"{https}/api/admin/hosting", ssl=pinned)).json()
            assert hosting["mode"] == "server" and hosting["fingerprint"] == fp and hosting["pcs"] == []
            assert not (server_data / "server" / "setup-code.txt").exists(), "the setup code is gone once used"

            async with aiohttp.ClientSession() as loop_session:
                r = await loop_session.get(f"http://127.0.0.1:{server_port}/")
                page = await r.text()
                assert r.status == 403 and "loopback" not in page, page
            if lan:
                r = await device.get(f"{http}/")
                page = await r.text()
                assert r.status == 403 and f"{https}/edit" in page and source in page, page

            export = {"format": FORMAT, "version": VERSION, "profile": {"name": "Salon", "icon": "home", "apps": [], "trigger": "manual"},
                      "pages": [{"name": "Accueil", "widgets": [{"type": "clock", "x": 0, "y": 0, "w": 4, "h": 2}]}]}
            r = await device.post(f"{https}/api/admin/import/preview", json=export, ssl=pinned)
            assert r.status == 200 and (await r.json())["name"] == "Salon"
            r = await device.post(f"{https}/api/admin/import", json=export, ssl=pinned)
            assert r.status == 200, await r.text()
            imported = (await r.json())["profile"]
            r = await device.put(f"{https}/api/admin/settings", ssl=pinned,
                                 json={"clients": [{"ip": source, "name": "Tablette", "can": "control"}],
                                       "casts": [{"ip": "192.0.2.250", "name": "Salon TV", "show": ""}]})
            assert r.status == 200, await r.text()
            r = await device.get(f"{http}/")
            assert r.status == 200, "an allowed screen opens the dashboard over plain HTTP"
            manifest = await (await device.get(f"{http}/api/manifest")).json()
            assert manifest["access"] == "control" and manifest["hosting"] == "server"

            casts = await (await device.get(f"{https}/api/admin/cast", ssl=pinned)).json()
            assert casts["casts"][0]["ip"] == "192.0.2.250" and casts["casts"][0]["url"].startswith(f"http://")
            assert str(server_port) in casts["url"]
            r = await device.post(f"{https}/api/admin/cast", json={"ip": "192.0.2.250", "action": "uncast"}, ssl=pinned)
            assert r.status == 200 and (await r.json())["ok"] is False
            stopped = lambda body: [bool(c.get("paused")) for c in body["casts"]]
            read = lambda: device.get(f"{https}/api/admin/cast", ssl=pinned)
            assert stopped(await (await read()).json()) == [True]
            r = await device.put(f"{https}/api/admin/settings", json={"casts": [{"ip": "192.0.2.250", "name": "Salon TV 2", "show": ""}]}, ssl=pinned)
            assert r.status == 200 and stopped(await (await read()).json()) == [True], "an editor that saves the list doesn't start the screen again"
            r = await device.post(f"{https}/api/admin/cast", json={"ip": "192.0.2.251", "action": "uncast"}, ssl=pinned)
            assert r.status == 404

            pairing = await (await device.post(f"{https}/api/admin/hosting/pair", json={"grants": {"edit": True, "manage_pcs": False}},
                                               ssl=pinned)).json()
            assert pairing["fingerprint"] == fp and pairing["code"] in pairing["link"] and pairing["grants"]["edit"]
            pc.start()
            async with aiohttp.ClientSession() as owner:
                async def pc_ready():
                    async with owner.get(f"{local_pc}/api/admin/link") as r:
                        return r.status == 200
                await until(pc_ready, 40, "the PC to start")
                bad = pairing["link"].replace(fp, "0" * 64)
                r = await owner.post(f"{local_pc}/api/admin/link/pair", json={"link": bad, "name": "PC Bureau"})
                assert r.status == 502, "a PC refuses a server whose certificate is not the one in the link"
                link = pairing["link"].replace(target, "127.0.0.1") if lan else pairing["link"]
                r = await owner.post(f"{local_pc}/api/admin/link/pair", json={"link": link, "name": "PC Bureau", "preset": "recommended"})
                assert r.status == 200, await r.text()
                r = await owner.post(f"{local_pc}/api/admin/link/pair", json={"link": link, "name": "PC Bureau"})
                assert r.status in (403, 502), "a pairing code works once"
                linked = await (await owner.get(f"{local_pc}/api/admin/link")).json()
                assert linked["linked"] and linked["preset"] == "recommended"

                async def online():
                    data = await (await device.get(f"{https}/api/admin/hosting", ssl=pinned)).json()
                    return data["pcs"] and data["pcs"][0]["online"] and data["pcs"][0]["actions"] and data["pcs"][0]
                desk = await until(online, 30, "the PC to come online on the server")
                assert desk["name"] == "PC Bureau" and desk["preset"] == "recommended"
                cid = desk["id"]
                manifest = await (await device.get(f"{https}/api/manifest", ssl=pinned)).json()
                remote = next(p for p in manifest["plugins"] if p["id"] == f"pc-{cid}")
                ids = {a["id"] for a in remote["actions"]}
                assert f"pc-{cid}.echo.touch" in ids and f"pc-{cid}.link.power" in ids
                assert f"pc-{cid}.windows.command" not in ids, "a free command line is never offered"

                run = lambda actions: device.post(f"{https}/api/admin/run", json={"actions": actions}, ssl=pinned)  # noqa: E731
                out = await (await run([{"do": f"pc-{cid}.echo.touch", "text": "bonjour"}])).json()
                assert out["errors"] == [], out
                assert (pc_data / "echo.txt").read_text().strip() == "bonjour"

                out = await (await run([{"do": f"pc-{cid}.link.power", "what": "shutdown"}])).json()
                assert out["errors"] and "PC Bureau" in out["errors"][0], out
                r = await device.put(f"{https}/api/admin/link/permissions", json={"preset": "all"}, ssl=pinned)
                assert r.status == 404, "a server has no way to grant itself rights on a PC"
                r = await owner.put(f"{local_pc}/api/admin/link/permissions", json={"preset": "none"})
                assert (await r.json())["preset"] == "none"

                async def refused():
                    out = await (await run([{"do": f"pc-{cid}.echo.touch", "text": "non"}])).json()
                    return out["errors"] and out
                await until(refused, 10, "the new rights to reach the server")
                assert "non" not in (pc_data / "echo.txt").read_text()

                rights = {**permissions.PRESETS["recommended"], "shutdown": True}
                await owner.put(f"{local_pc}/api/admin/link/permissions", json={"permissions": rights})

                async def may_shutdown():
                    data = await (await device.get(f"{https}/api/admin/hosting", ssl=pinned)).json()
                    return data["pcs"][0]["permissions"]["shutdown"]
                await until(may_shutdown, 10, "the shutdown right")
                out = await (await run([{"do": f"pc-{cid}.link.power", "what": "shutdown", "delay": "60"}])).json()
                assert out["errors"] == [], out
                state = await (await owner.get(f"{local_pc}/api/admin/link")).json()
                assert state["pending"]["what"] == "shutdown" and state["pending"]["delay"] == 60
                await run([{"do": f"pc-{cid}.link.cancel_power"}])
                state = await (await owner.get(f"{local_pc}/api/admin/link")).json()
                assert state["pending"] is None and state["recent"][0]["result"] == "cancelled_server"

                await relay_checks(device, owner, https, http, pinned, local_pc, cid, source, pc_data)
                await layout_checks(device, owner, https, http, pinned, local_pc, cid, source)
                await source_checks(device, owner, https, http, pinned, local_pc, cid, source, pc_data, pc)

                server.stop()
                # Windows has no SIGTERM: terminate() kills the process, so only elsewhere does the exit code tell a clean stop.
                assert server.proc.returncode == 0 or os.name == "nt", server.tail()
                server.start()

                async def back():
                    data = await (await device.get(f"{https}/api/admin/hosting", ssl=pinned)).json()
                    return data["pcs"] and data["pcs"][0]["online"]
                await until(back, 45, "the PC to reconnect after the server restarted")
                deck = await (await device.get(f"{https}/api/admin/settings", ssl=pinned)).json()
                assert deck["settings"]["clients"][0]["name"] == "Tablette"
                r = await device.get(f"{https}/api/admin/export?profile={imported}", ssl=pinned)
                saved = await r.json()
                assert r.status == 200 and saved["profile"]["name"] == "Salon", saved
                out = await (await run([{"do": f"pc-{cid}.echo.touch", "text": "encore"}])).json()
                assert out["errors"] == [], out

                r = await device.put(f"{https}/api/admin/plugin/homeassistant", ssl=pinned,
                                     json={"config": {"url": ha_url, "token": ha_token}, "enabled": True})
                assert r.status == 200
                pc.stop()

                async def offline():
                    data = await (await device.get(f"{https}/api/admin/hosting", ssl=pinned)).json()
                    return not data["pcs"][0]["online"]
                await until(offline, 20, "the PC to show as offline")
                noon = {"id": "noon", "name": "Midi", "on": True, "trigger": {"kind": "time", "at": "12:00", "days": []},
                        "actions": [{"do": "homeassistant.light", "light": "light.ceiling", "mode": "off"},
                                    {"do": f"pc-{cid}.link.power", "what": "shutdown", "delay": "60"}]}
                await add_automation(device, https, pinned, noon)

                async def ha_ready():
                    out = await (await run([{"do": "homeassistant.light", "light": "light.kitchen", "mode": "off"}])).json()
                    return not out["errors"]
                await until(ha_ready, 20, "Home Assistant to connect")
                out = await (await device.post(f"{https}/api/admin/automation/noon/run", ssl=pinned)).json()
                activity = await (await device.get(f"{https}/api/admin/automations/activity", ssl=pinned)).json()
                entry = next(h for h in activity["runs"] if h["id"] == "noon")
                assert any("offline" in e.lower() and "not be run later" in e.lower() for e in entry["errors"]), entry
                assert ("light", "turn_off", "light.ceiling", None) in fake.calls, fake.calls
                log = (await (await device.get(f"{https}/api/admin/hosting", ssl=pinned)).json())["log"]
                assert log[0]["result"] == "offline" and log[0]["do"] == "link.power"

                pc.start()
                await until(back, 45, "the PC to come back")
                await asyncio.sleep(1.5)
                state = await (await owner.get(f"{local_pc}/api/admin/link")).json()
                assert state["pending"] is None and not any(r["do"].startswith("link.power") for r in state["recent"]), state

                r = await owner.get(f"{local_pc}/edit")
                assert r.status == 200
                manifest = await (await owner.get(f"{local_pc}/api/manifest")).json()
                assert manifest["access"] == "admin" and manifest["hosting"] == "local"
                assert "windows" in {p["id"] for p in manifest["plugins"]}

                r = await device.delete(f"{https}/api/admin/hosting/pcs/{cid}", ssl=pinned)
                assert r.status == 200

                async def forgotten():
                    data = await (await owner.get(f"{local_pc}/api/admin/link")).json()
                    return not data["linked"] and data
                data = await until(forgotten, 15, "the PC to forget the server")
                assert not (pc_data / "link" / "pc.key").exists()
                out = await (await run([{"do": f"pc-{cid}.echo.touch", "text": "after"}])).json()
                assert out["errors"]

            r = await device.post(f"{https}/api/admin/hosting/sessions/close", ssl=pinned)
            assert r.status == 200
            r = await device.get(f"{https}/api/admin/hosting", ssl=pinned)
            assert r.status == 401
    except BaseException:
        print("--- server log ---\n" + server.tail() + "\n--- pc log ---\n" + pc.tail(), flush=True)
        raise
    finally:
        pc.stop()
        server.stop()
        await ha_runner.cleanup()


async def live(session, url, **kw):
    got = {}
    async with session.get(f"{url}/api/events", **kw) as stream:
        async for line in stream.content:
            text = line.decode().strip()
            if text.startswith("event: ") and text[7:] in ("deck", "state"):
                got[text[7:]] = json.loads((await stream.content.readline()).decode().removeprefix("data: "))
                if len(got) == 2:
                    break
    return got["deck"], got["state"]


async def relay_checks(device, owner, https, http, pinned, local_pc, cid, source, pc_data):
    server_deck, _ = await live(device, https, ssl=pinned)
    server_pages = [p.get("name") for p in server_deck["pages"]]

    first = await (await owner.get(f"{local_pc}/api/admin/link")).json()
    assert first["pages"] == "pc", "linking keeps the PC's pages until the owner picks the server's"
    r = await owner.put(f"{local_pc}/api/admin/link/pages", json={"pages": "server"})
    assert r.status == 200, await r.text()

    async def mirrored():
        state = await (await owner.get(f"{local_pc}/api/admin/link")).json()
        pc_deck, _ = await live(owner, local_pc)
        return state["mirroring"] and [p.get("name") for p in pc_deck["pages"]] == server_pages and state
    state = await until(mirrored, 20, "the PC's screens to show the server's pages")
    assert state["pages"] == "server" and state["grants"]["show"] and not state["grants"]["manage_devices"]

    run_pc = lambda actions: owner.post(f"{local_pc}/api/admin/run", json={"actions": actions})  # noqa: E731
    out = await (await run_pc([{"do": "flow.set", "name": "relay", "value": "via-pc"}])).json()
    assert out["errors"] == [], out

    async def server_has_it():
        _, readings = await live(device, https, ssl=pinned)
        return (readings.get("vars") or {}).get("relay") == "via-pc"
    await until(server_has_it, 10, "the press on the PC to run on the server")

    async def pc_reads_it():
        _, readings = await live(owner, local_pc)
        return (readings.get("vars") or {}).get("relay") == "via-pc"
    await until(pc_reads_it, 10, "the server's readings to reach the PC")

    out = await (await run_pc([{"do": f"pc-{cid}.echo.touch", "text": "relai"}, {"do": "echo.touch", "text": "local"}])).json()
    assert out["errors"] == [], out
    lines = (pc_data / "echo.txt").read_text().split()
    assert "relai" in lines and "local" in lines

    deck = dict(server_deck)
    button = {"id": "relay-button", "type": "button", "x": 0, "y": 4, "w": 2, "h": 2, "label": "Echo",
              "actions": [{"do": f"pc-{cid}.echo.touch", "text": "bouton"}]}
    deck["pages"] = [{**deck["pages"][0], "widgets": [*deck["pages"][0].get("widgets", []), button]}, *deck["pages"][1:]]
    r = await device.put(f"{https}/api/admin/deck", json=deck, ssl=pinned)
    assert r.status == 200, await r.text()
    r = await device.post(f"{http}/api/press/relay-button")
    assert r.status == 200 and (await r.json())["errors"] == [], "the tablet may control the PC by default"
    assert "bouton" in (pc_data / "echo.txt").read_text()
    r = await device.put(f"{https}/api/admin/hosting/rules", json={"device": f"b:{source}", "pc": cid, "allow": False}, ssl=pinned)
    assert r.status == 200 and (await r.json())["overview"]["denied"] == {f"b:{source}": [cid]}
    out = await (await device.post(f"{http}/api/press/relay-button")).json()
    assert out["errors"] and "Tablette" in out["errors"][0], out
    log = (await (await device.get(f"{https}/api/admin/hosting", ssl=pinned)).json())["log"]
    assert log[0]["result"] == "refused_device", log[0]

    async def sees_tablet():
        data = await (await owner.get(f"{local_pc}/api/admin/link")).json()
        overview = data.get("overview") or {}
        return any(d["id"] == f"b:{source}" for d in overview.get("server", {}).get("devices", [])) and overview
    overview = await until(sees_tablet, 10, "the PC to see the server's devices")
    assert overview["me"] == cid and overview["denied"] == {f"b:{source}": [cid]}
    manage = lambda change: owner.post(f"{local_pc}/api/admin/link/manage", json=change)  # noqa: E731
    r = await manage({"op": "rule", "device": f"b:{source}", "pc": cid, "allow": True})
    assert r.status == 403, "a PC may not manage the server's devices unless the server allows it"
    r = await manage({"op": "rule", "device": f"{cid}/s:DECK1", "pc": cid, "allow": False})
    assert r.status == 200, "a PC always decides for its own screens"
    r = await device.put(f"{https}/api/admin/hosting/rules", json={"device": f"{cid}/s:DECK1", "pc": cid, "allow": True}, ssl=pinned)
    assert r.status == 403, "the server's editor never changes a rule a PC set for its own screen"
    r = await manage({"op": "grants", "pc": cid, "grants": {"manage_pcs": True}})
    assert r.status == 403, "a PC never grants itself anything"
    r = await device.put(f"{https}/api/admin/hosting/pcs/{cid}/grants", json={"grants": {"manage_devices": True}}, ssl=pinned)
    assert r.status == 200

    async def may_manage():
        data = await (await owner.get(f"{local_pc}/api/admin/link")).json()
        return data["grants"]["manage_devices"]
    await until(may_manage, 10, "the new grant to reach the PC")
    r = await manage({"op": "rule", "device": f"b:{source}", "pc": cid, "allow": True})
    assert r.status == 200, await r.text()
    r = await manage({"op": "can", "device": f"b:{source}", "can": "view"})
    assert r.status == 200, await r.text()
    settings = await (await device.get(f"{https}/api/admin/settings", ssl=pinned)).json()
    assert settings["settings"]["clients"][0]["can"] == "view"
    r = await manage({"op": "can", "device": f"b:{source}", "can": "control"})
    assert r.status == 200
    hosting = await (await device.get(f"{https}/api/admin/hosting", ssl=pinned)).json()
    assert hosting["overview"]["denied"] == {f"{cid}/s:DECK1": [cid]}
    out = await (await device.post(f"{http}/api/press/relay-button")).json()
    assert out["errors"] == [], out

    pc_name = hosting["pcs"][0]["name"]
    base, _ = await live(device, https, ssl=pinned)
    power = {"id": "aim-power", "type": "button", "x": 0, "y": 0, "w": 2, "h": 2, "actions": [{"do": "link.power", "what": "restart"}]}
    missing = {"id": "aim-missing", "type": "button", "x": 2, "y": 0, "w": 2, "h": 2, "actions": [{"do": "windows.no_such_thing"}]}
    aimed_page = {"id": "aimed", "name": "Aimed", "icon": "grid", "cols": 8, "rows": 5, "machine": f"pc:{cid}", "widgets": [power, missing]}
    auto_page = {"id": "auto", "name": "Auto", "icon": "grid", "cols": 8, "rows": 5, "machine": "nowhere",
                 "widgets": [{**power, "id": "auto-power"}]}
    r = await device.put(f"{https}/api/admin/deck", json={**base, "pages": [*base["pages"], aimed_page, auto_page]}, ssl=pinned)
    assert r.status == 200, await r.text()
    r = await device.put(f"{https}/api/admin/deck", json=base, ssl=pinned)
    assert r.status == 409, "a save from pages someone else changed since is refused"
    r = await device.put(f"{https}/api/admin/deck", json={**base, "pages": [*base["pages"], aimed_page, auto_page]}, ssl=pinned)
    assert r.status == 200, "the same save sent again, by an editor that did not get the answer"
    base.pop("rev")
    saved, _ = await live(device, https, ssl=pinned)
    assert "machine" not in saved["pages"][-1] and saved["pages"][-2]["machine"] == f"pc:{cid}", "an unknown machine is dropped"
    out = await (await device.post(f"{http}/api/press/aim-power")).json()
    assert len(out["errors"]) == 1 and pc_name in out["errors"][0], out
    log = (await (await device.get(f"{https}/api/admin/hosting", ssl=pinned)).json())["log"]
    assert log[0]["result"] == "refused", log[0]
    out = await (await device.post(f"{http}/api/press/aim-missing")).json()
    assert len(out["errors"]) == 1 and pc_name in out["errors"][0], out
    out = await (await device.post(f"{http}/api/press/auto-power")).json()
    assert len(out["errors"]) == 1 and pc_name in out["errors"][0], "Auto on a screen of the server is the first linked PC"
    r = await device.put(f"{https}/api/admin/hosting/partner", json={"device": f"b:{source}", "pc": "server"}, ssl=pinned)
    assert r.status == 200 and (await r.json())["overview"]["partners"] == {f"b:{source}": "server"}
    out = await (await device.post(f"{http}/api/press/auto-power")).json()
    assert len(out["errors"]) == 1 and pc_name not in out["errors"][0], "a screen set to pilot the server acts on it"
    r = await device.put(f"{https}/api/admin/hosting/partner", json={"device": f"b:{source}", "pc": cid}, ssl=pinned)
    assert r.status == 200 and (await r.json())["overview"]["partners"] == {f"b:{source}": cid}
    tablet_deck, _ = await live(device, http)
    assert tablet_deck["machine"] == {"me": "server", "auto": f"pc:{cid}", "bound": tablet_deck["machine"]["bound"]}, tablet_deck.get("machine")
    out = await (await device.post(f"{http}/api/press/auto-power")).json()
    assert len(out["errors"]) == 1 and pc_name in out["errors"][0], "Auto follows the PC beside the screen"
    rights = (await (await owner.get(f"{local_pc}/api/admin/link")).json())["permissions"]
    await owner.put(f"{local_pc}/api/admin/link/permissions", json={"permissions": {**rights, "control": False}})

    async def no_control():
        data = await (await device.get(f"{https}/api/admin/hosting", ssl=pinned)).json()
        return not data["pcs"][0]["permissions"]["control"]
    await until(no_control, 10, "the PC to stop letting the server control it")
    slider = {"id": "aim-volume", "type": "slider", "x": 4, "y": 0, "w": 2, "h": 6, "control": "windows.volume"}
    r = await device.put(f"{https}/api/admin/deck", json={**base, "pages": [*base["pages"], {**aimed_page, "widgets": [slider]}]}, ssl=pinned)
    assert r.status == 200
    r = await device.post(f"{http}/api/control/aim-volume", json={"value": 0.3})
    assert r.status == 400 and pc_name in await r.text(), (r.status, await r.text())
    out = await (await device.post(f"{http}/api/tap/aim-volume")).json()
    assert len(out["errors"]) == 1 and pc_name in out["errors"][0], out
    await owner.put(f"{local_pc}/api/admin/link/permissions", json={"permissions": rights})
    r = await device.put(f"{https}/api/admin/hosting/partner", json={"device": f"b:{source}", "pc": "deadbeef"}, ssl=pinned)
    assert r.status == 404
    r = await device.put(f"{https}/api/admin/hosting/partner", json={"device": f"b:{source}", "pc": ""}, ssl=pinned)
    assert r.status == 200 and (await r.json())["overview"]["partners"] == {}
    r = await device.put(f"{https}/api/admin/deck", json=base, ssl=pinned)
    assert r.status == 200

    edited = await (await device.get(f"{https}/api/admin/hosting", ssl=pinned)).json()
    assert edited["pcs"][0]["grants"]["edit"]
    server_deck, _ = await live(device, https, ssl=pinned)
    renamed = {**server_deck, "pages": [{**server_deck["pages"][0], "name": "Salon"}, *server_deck["pages"][1:]]}
    r = await owner.put(f"{local_pc}/api/admin/deck?deck=server", json=renamed)
    assert r.status == 200, await r.text()
    server_deck, _ = await live(device, https, ssl=pinned)
    assert server_deck["pages"][0]["name"] == "Salon"
    server_pages = [p.get("name") for p in server_deck["pages"]]
    log = (await (await device.get(f"{https}/api/admin/hosting", ssl=pinned)).json())["log"]
    assert log[0]["result"] == "edited", log[0]
    async def labelled():
        data = await (await owner.get(f"{local_pc}/api/admin/server-actions")).json()
        return data["groups"] and data
    catalog = await until(labelled, 10, "the server's labelled actions to reach the PC")
    assert catalog["zone"]["utc"].startswith("UTC") and all(g["id"] != f"pc-{cid}" and g["actions"] for g in catalog["groups"]), catalog["zone"]
    r = await owner.get(f"{local_pc}/api/admin/automations/activity?deck=server")
    assert r.status == 200 and "runs" in await r.json()
    r = await owner.post(f"{local_pc}/api/admin/automation/nope/run?deck=server")
    assert r.status == 404, "a run asked from the PC goes to the server's automations"
    exported = await (await owner.get(f"{local_pc}/api/admin/export?deck=server")).json()
    assert [p.get("name") for p in exported["pages"]] == server_pages, exported["pages"]
    for path in ("/api/admin/deck/restore", "/api/admin/starter"):
        r = await owner.post(f"{local_pc}{path}?deck=server", json={"kind": "general"})
        assert r.status == 403, (path, r.status)
    assert (await live(device, https, ssl=pinned))[0]["pages"] == server_deck["pages"], "the server's pages are untouched"
    r = await device.put(f"{https}/api/admin/hosting/pcs/{cid}/grants", json={"grants": {"edit": False}}, ssl=pinned)
    assert r.status == 200

    async def no_edit():
        return not (await (await owner.get(f"{local_pc}/api/admin/link")).json())["grants"]["edit"]
    await until(no_edit, 10, "the PC to lose the right to edit")
    r = await owner.put(f"{local_pc}/api/admin/deck?deck=server", json=server_deck)
    assert r.status == 403, "a PC edits the server's pages only when the server lets it"
    await device.put(f"{https}/api/admin/hosting/pcs/{cid}/grants", json={"grants": {"edit": True}}, ssl=pinned)

    r = await owner.put(f"{local_pc}/api/admin/link/pages", json={"pages": "pc"})
    assert r.status == 200 and not (await r.json())["mirroring"]
    r = await owner.put(f"{local_pc}/api/admin/link/pages", json={"device": "b:10.9.8.7", "pages": "server"})
    assert r.status == 200 and (await r.json())["mirroring"], "one screen on the server's pages keeps the relay on"
    pc_deck, _ = await live(owner, local_pc)
    assert [p.get("name") for p in pc_deck["pages"]] != server_pages, "the other screens keep this PC's pages"
    link = (await (await owner.get(f"{local_pc}/api/manifest")).json())["link"]
    assert link["pages"] == "pc" and link["screens"] == {"b:10.9.8.7": "server"}, link
    assert [p["name"] for p in link["decks"]["server"]["pages"]] == server_pages
    assert [p["name"] for p in link["decks"]["pc"]["pages"]] == [p.get("name") for p in pc_deck["pages"] if p.get("target") != "streamdeck"]
    assert all(set(p) == {"id", "name", "icon", "pages"} for p in link["decks"]["server"]["profiles"])
    r = await owner.put(f"{local_pc}/api/admin/link/pages", json={"device": "b:10.9.8.7"})
    assert r.status == 200 and not (await r.json())["mirroring"]
    r = await owner.put(f"{local_pc}/api/admin/link/pages", json={"device": "../etc", "pages": "server"})
    assert r.status == 400
    r = await owner.put(f"{local_pc}/api/admin/link/pages", json={"pages": "server"})
    assert (await r.json())["mirroring"]

    r = await owner.put(f"{local_pc}/api/admin/link/pages", json={"pages": "pc"})
    assert r.status == 200 and not (await r.json())["mirroring"]
    pc_deck, _ = await live(owner, local_pc)
    assert [p.get("name") for p in pc_deck["pages"]] != server_pages
    r = await owner.put(f"{local_pc}/api/admin/link/pages", json={"pages": "server"})
    assert (await r.json())["mirroring"]

    r = await device.put(f"{https}/api/admin/hosting/pcs/{cid}/grants", json={"grants": {"show": False, "manage_devices": False}},
                         ssl=pinned)
    assert r.status == 200

    async def own_pages():
        data = await (await owner.get(f"{local_pc}/api/admin/link")).json()
        return not data["mirroring"] and not data["grants"]["show"]
    await until(own_pages, 10, "the PC to show its own pages again")
    await device.put(f"{https}/api/admin/hosting/pcs/{cid}/grants", json={"grants": {"show": True}}, ssl=pinned)


async def layout_checks(device, owner, https, http, pinned, local_pc, cid, source):
    """The places of the widgets on one screen, across a server and a PC that both edit the pages and both have screens."""
    tablet, hidden = f"b:{source}", "c:10.9.9.9@l"
    await owner.put(f"{local_pc}/api/admin/link/pages", json={"pages": "server"})
    grant = lambda grants: device.put(f"{https}/api/admin/hosting/pcs/{cid}/grants", json={"grants": grants}, ssl=pinned)  # noqa: E731
    theirs = lambda: live(owner, local_pc, params={"deck": "server"})  # noqa: E731
    base, _ = await live(device, https, ssl=pinned)
    wid = base["pages"][0]["widgets"][0]["id"]
    places = lambda x: {"cols": 8, "rows": 5, "at": {wid: [x, 0, 2, 2]}}  # noqa: E731
    layouts = {f"{tablet}@l": places(1), f"{cid}/pc@l": places(2), hidden: places(3), "1280x800": places(4), f"11112222/{tablet}@l": places(5)}
    r = await device.put(f"{https}/api/admin/deck", json={**base, "pages": [{**base["pages"][0], "layouts": layouts}, *base["pages"][1:]]}, ssl=pinned)
    assert r.status == 200, await r.text()

    seen, _ = await live(device, http)
    assert seen["layout_key"] == tablet and set(seen["pages"][0]["layouts"]) == {f"{tablet}@l", "1280x800"}, "a screen gets its own places"
    assert "10.9.9.9" not in json.dumps(seen), "and never the address of another screen"

    async def on_pc():
        cfg, _ = await live(owner, local_pc)
        return cfg["layout_key"] == f"{cid}/pc" and f"{cid}/pc@l" in (cfg["pages"][0].get("layouts") or {})
    await until(on_pc, 10, "the PC's own window to get its places in the server's pages")

    r = await device.post(f"{http}/api/screen", json={"page": seen["pages"][0]["id"], "profile": None, "asleep": False, "size": [800, 1280, 2]})
    assert r.status == 200, await r.text()

    async def sized(ask, name):
        found = await (await ask).json()
        return next((d["sizes"].get("p") for d in found if d["id"] == name), None) == [800, 1280, 2]
    assert await sized(device.get(f"{https}/api/admin/canvases", ssl=pinned), tablet)
    await until(lambda: sized(owner.get(f"{local_pc}/api/admin/canvases", params={"deck": "server"}), tablet), 15, "the PC to learn the size of a server's screen")

    assert (await grant({"see_devices": False})).status == 200

    async def blind():
        cfg, _ = await theirs()
        return "10.9.9.9" not in json.dumps(cfg) and cfg
    cfg = await until(blind, 10, "the addresses to leave a PC that may not see the devices")
    assert set(cfg["pages"][0]["layouts"]) == {f"{cid}/pc@l", "1280x800"}, cfg["pages"][0]["layouts"]
    cfg["pages"][0]["layouts"] = {f"{cid}/pc@l": places(6)}
    for _ in range(2):
        r = await owner.put(f"{local_pc}/api/admin/deck", params={"deck": "server"}, json=cfg)
        assert r.status == 200, await r.text()
        cfg["rev"] = (await r.json())["rev"]
    kept = (await live(device, https, ssl=pinned))[0]["pages"][0]["layouts"]
    assert kept == {f"{tablet}@l": places(1), f"{cid}/pc@l": places(6), hidden: places(3), f"11112222/{tablet}@l": places(5)}, "a PC changes its own and loses none of the others"
    assert (await grant({"see_devices": True})).status == 200

    async def sees_again():
        cfg, _ = await theirs()
        return hidden in cfg["pages"][0]["layouts"]
    await until(sees_again, 10, "the right to bring the places back")


async def source_checks(device, owner, https, http, pinned, local_pc, cid, source, pc_data, pc):
    """A screen of the server set to show the PC's pages first: it takes them while the PC is on, and the server's otherwise."""
    tablet = f"b:{source}"
    put = lambda sources, to=tablet: device.put(f"{https}/api/admin/hosting/sources", json={"device": to, "sources": sources}, ssl=pinned)  # noqa: E731
    for sources, to in (([cid, "ffffffff"], tablet), ([cid], "b:203.0.113.7"), ("server", tablet)):
        assert (await put(sources, to)).status == 400, (sources, to)
    r = await put([cid, "server"])
    assert r.status == 200, await r.text()
    shown = next(d for d in (await r.json())["overview"]["server"]["devices"] if d["id"] == tablet)
    assert shown["sources"] == [cid, "server"] and shown["showing"] == "server", "the PC does not share its pages yet"

    mine, _ = await live(owner, local_pc, params={"deck": "pc"})
    button = {"id": "own-button", "type": "button", "x": 0, "y": 0, "w": 2, "h": 2, "label": "Own", "actions": [{"do": "echo.touch", "text": "du-serveur"}]}
    page = {"id": "own-page", "name": "Bureau du PC", "icon": "grid", "cols": 8, "rows": 5, "widgets": [button],
            "layouts": {f"{name}@l": {"cols": 8, "rows": 5, "at": {"own-button": [4, 4, 2, 2]}} for name in (f"server/{tablet}", tablet, "server/c:10.9.9.9")}}
    r = await owner.put(f"{local_pc}/api/admin/deck", json={**mine, "pages": [page, *mine["pages"]]})
    assert r.status == 200, await r.text()
    assert (await device.post(f"{http}/api/press/own-button")).status == 404, "the server has no such tile"

    async def switched(stream, me):
        async for line in stream.content:
            if line.decode().strip() == "event: deck":
                deck = json.loads((await stream.content.readline()).decode().removeprefix("data: "))
                if deck["machine"]["me"] == me:
                    return deck

    async def reading(stream, key, value):
        async for line in stream.content:
            if line.decode().strip() == "event: state":
                if json.loads((await stream.content.readline()).decode().removeprefix("data: ")).get(key) == value:
                    return True

    rights = (await (await owner.get(f"{local_pc}/api/admin/link")).json())["permissions"]
    async with device.get(f"{http}/api/events") as stream:
        deck = await asyncio.wait_for(switched(stream, "server"), 10)
        assert "own-page" not in [p["id"] for p in deck["pages"]]
        await owner.put(f"{local_pc}/api/admin/link/permissions", json={"permissions": {**rights, "pages": True}})
        deck = await asyncio.wait_for(switched(stream, f"pc:{cid}"), 20)
        assert deck["pages"][0]["id"] == "own-page" and deck["machine"]["auto"] == f"pc:{cid}", "pushed to the open screen, with no reload"
        assert deck["layout_key"] == f"server/{tablet}" and list(deck["pages"][0]["layouts"]) == [f"server/{tablet}@l"], "with the places the PC keeps for it"

        manifest = await (await device.get(f"{http}/api/manifest")).json()
        ids = {p["id"] for p in manifest["plugins"]}
        assert "echo" in ids and f"pc-{cid}" not in ids and manifest["hosting"] == "server", ids
        assert all(not p["script"] or p["script"].startswith(f"/ext/{p['id']}/") for p in manifest["plugins"])
        edited = await (await device.get(f"{https}/api/manifest", ssl=pinned, headers={"Referer": f"{https}/edit"})).json()
        assert f"pc-{cid}" in {p["id"] for p in edited["plugins"]}, "the editor keeps the server's own"
        r = await device.post(f"{http}/api/press/own-button")
        assert r.status == 200 and (await r.json())["errors"] == [], await r.text()
        assert "du-serveur" in (pc_data / "echo.txt").read_text(), "the press ran on the PC, as on one of its screens"
        assert await asyncio.wait_for(reading(stream, "echo", {"last": "du-serveur"}), 10), "the PC's own readings reach the open screen"
        _, readings = await live(device, http)
        assert readings["echo"] == {"last": "du-serveur"}, "and a screen that opens later"
        hosting = await (await device.get(f"{https}/api/admin/hosting", ssl=pinned)).json()
        assert next(d for d in hosting["overview"]["server"]["devices"] if d["id"] == tablet)["showing"] == cid

        pc.stop()
        deck = await asyncio.wait_for(switched(stream, "server"), 30)
        assert "own-page" not in [p["id"] for p in deck["pages"]], "the PC is off: the server's pages"
        pc.start()
        await asyncio.wait_for(switched(stream, f"pc:{cid}"), 60)
        r = await put(["server"])
        assert r.status == 200
        await asyncio.wait_for(switched(stream, "server"), 10)
    await owner.put(f"{local_pc}/api/admin/link/permissions", json={"permissions": rights})


async def add_automation(device, https, pinned, automation):
    async with device.get(f"{https}/api/events", ssl=pinned) as stream:
        deck = None
        async for line in stream.content:
            text = line.decode().strip()
            if text.startswith("event: deck"):
                deck = json.loads((await stream.content.readline()).decode().removeprefix("data: "))
                break
    deck["automations"] = [a for a in deck.get("automations", []) if a.get("id") != automation["id"]] + [automation]
    r = await device.put(f"{https}/api/admin/deck", json=deck, ssl=pinned)
    assert r.status == 200, await r.text()


async def main():
    # The server mode targets Linux and Docker. The full path with two real processes runs there (and in CI's
    # server workflow); elsewhere the other tests of this folder still cover the rights, the passwords and the certificates.
    if sys.platform.startswith("linux") or os.environ.get("DASHHUB_HOSTING_E2E") == "1":
        with tempfile.TemporaryDirectory(prefix="dashhub-hosting-") as tmp:
            await end_to_end(Path(tmp))
    else:
        print("End-to-end server checks skipped: they run on Linux.")
    print("DashHub Server: all checks passed.")


if __name__ == "__main__":
    asyncio.run(main())
