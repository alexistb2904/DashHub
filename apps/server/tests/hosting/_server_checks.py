"""The steps of the end to end test that a linked server and PC go through once they run."""
import asyncio
import json

from _processes import until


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
