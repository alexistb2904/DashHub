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
from _server_checks import add_automation, layout_checks, relay_checks, source_checks  # noqa: E402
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
