import asyncio
import ctypes as C
import json
import os
import re
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import aiohttp

from activity_x11_smoke import library

ROOT = Path(__file__).resolve().parents[2]
xid, ptr, int_, uint = C.c_ulong, C.c_void_p, C.c_int, C.c_uint


def fixture_window(name, title):
    assert re.fullmatch(r"localhost:\d{2,4}(?:\.0)?", os.environ.get("DISPLAY", ""))
    assert os.environ.get("DASHHUB_TEST_X11_DISPLAY") == os.environ["DISPLAY"]
    assert os.environ.get("XAUTHORITY")
    C.CDLL(None).prctl(15, name.encode(), 0, 0, 0)
    x = library("libX11.so.6", [
        ("XOpenDisplay", ptr, [C.c_char_p]), ("XDefaultRootWindow", xid, [ptr]),
        ("XCreateSimpleWindow", xid, [ptr, xid, int_, int_, uint, uint, uint, xid, xid]),
        ("XInternAtom", xid, [ptr, C.c_char_p, int_]),
        ("XChangeProperty", int_, [ptr, xid, xid, xid, int_, int_, ptr, int_]),
        ("XMapWindow", int_, [ptr, xid]), ("XSetInputFocus", int_, [ptr, xid, int_, xid]),
        ("XSync", int_, [ptr, int_]),
    ])
    xt = library("libXtst.so.6", [("XTestFakeMotionEvent", int_, [ptr, int_, int_, int_, xid])])
    display = x.XOpenDisplay(None)
    assert display, "Cannot open the disposable display."
    root = x.XDefaultRootWindow(display)
    wid = x.XCreateSimpleWindow(display, root, 20, 20, 230, 160, 0, 0, 0)

    def put(window, key, kind, value):
        data, bits, size = (C.create_string_buffer(value), 8, len(value)) if isinstance(value, bytes) else (xid(value), 32, 1)
        x.XChangeProperty(display, window, x.XInternAtom(display, key, 0), x.XInternAtom(display, kind, 0),
                          bits, 0, C.byref(data), size)

    put(wid, b"_NET_WM_PID", b"CARDINAL", os.getpid())
    put(wid, b"_NET_WM_NAME", b"UTF8_STRING", title.encode())
    x.XMapWindow(display, wid)
    for line in sys.stdin:
        if line.strip() == "focus":
            x.XSetInputFocus(display, wid, 0, 0)
            put(root, b"_NET_ACTIVE_WINDOW", b"WINDOW", wid)
        elif line.strip() == "input":
            xt.XTestFakeMotionEvent(display, 0, int(time.monotonic() * 100) % 100, 25, 0)
        x.XSync(display, 0)
        print("ok", flush=True)


async def start(data):
    home = data / "home"
    home.mkdir(exist_ok=True)
    env = {**os.environ, "PYTHONPATH": str(ROOT / "apps" / "server"), "DASHHUB_DATA": str(data),
           "HOME": str(home), "USERPROFILE": str(home), "CODEX_HOME": str(home / ".codex"),
           "XDG_DATA_HOME": str(home / "data"), "XDG_CONFIG_HOME": str(home / "config")}
    packed = env.get("DASHHUB_TEST_EXE")
    command = [packed] if packed else [sys.executable, "-m", "dashhub"]
    child = await asyncio.create_subprocess_exec(*command, "--managed", env=env, cwd=ROOT, stdin=asyncio.subprocess.PIPE,
                                                  stdout=asyncio.subprocess.PIPE)
    async with asyncio.timeout(30):
        while line := await child.stdout.readline():
            if line.startswith(b"DASHHUB ") and b'"ready"' in line:
                return child
    raise RuntimeError((data / "dashhub.log").read_text())


async def stop(child):
    if child.returncode is None:
        child.stdin.write(b"quit\n")
        await child.stdin.drain()
        try:
            await asyncio.wait_for(child.wait(), 10)
        except asyncio.TimeoutError:
            child.kill()
            await child.wait()
    assert child.returncode == 0


async def run():
    with tempfile.TemporaryDirectory(prefix="dashhub-activity-runtime-") as raw:
        data = Path(raw)
        with socket.socket() as test_socket:
            test_socket.bind(("127.0.0.1", 0))
            port = test_socket.getsockname()[1]
        (data / "settings.json").write_text(json.dumps({
            "port": port, "pc_ip": "127.0.0.1", "onboarded": True, "casts": [],
            "clients": [{"ip": "127.0.0.2", "can": "view"}, {"ip": "127.0.0.3", "can": "control"}],
            "others": "none", "opted": [],
        }))
        repo = data / "FixtureProject"
        repo.mkdir()
        subprocess.run(["git", "init", "-q", "-b", "fixture-first", str(repo)], check=True)
        (repo / "compute.py").write_text("print('synthetic fixture')\n")
        windows = []
        server = await start(data)
        base = f"http://127.0.0.1:{port}"
        events = []
        async with aiohttp.ClientSession() as session:
            async def req(path, method="GET", expected=200, client=session, **kw):
                async with client.request(method, base + path, **kw) as response:
                    body = await response.text()
                    assert response.status == expected, (path, response.status, body[:300])
                    return json.loads(body) if response.content_type == "application/json" else body

            async def wait_for(predicate, seconds=17):
                async with asyncio.timeout(seconds):
                    while True:
                        metrics = await req("/p/activity/metrics")
                        if predicate(metrics):
                            return metrics
                        await asyncio.sleep(.35)

            async def switch(proc, put="focus"):
                proc.stdin.write((put + "\n").encode())
                await proc.stdin.drain()
                assert await proc.stdout.readline() == b"ok\n"

            async def window(name, title):
                proc = await asyncio.create_subprocess_exec(sys.executable, __file__, "--window", name, title, cwd=repo,
                                                            stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE)
                windows.append(proc)
                await switch(proc)
                await switch(proc, "input")
                return proc

            db_path = data / "storage" / "activity.db"
            try:
                status = await req("/api/manifest")
                plugin = next(p for p in status["plugins"] if p["id"] == "activity")
                assert not plugin["enabled"] and not db_path.exists()
                await req("/p/activity/metrics", expected=404)
                events.append("disabled startup: no database, no stats route")
                await req("/api/admin/plugin/activity", "PUT", json={
                    "enabled": True, "config": {"idle_seconds": 15, "exclude_apps": ["fixturehidden"],
                                                 "rules": ["fixturegame=gaming"]},
                })
                first = await window("code", "compute.py - FixtureProject - Visual Studio Code")
                current = await wait_for(lambda m: m["current"]["language"] == "Python")
                assert current["current"]["project"] == "FixtureProject"
                assert current["current"]["branch"] == "fixture-first", current["current"]
                (repo / ".git" / "HEAD").write_text("ref: refs/heads/fixture-second\n")
                current = await wait_for(lambda m: m["current"]["branch"] == "fixture-second")
                assert current["idle_available"] and current["backend"] == "x11"
                events.append("X11 editor PID/title, local Git project, branch change and language via production server")
                second = await window("fixturegame", "Gaming fixture")
                await wait_for(lambda m: m["current"]["category"] == "gaming")
                await req("/api/admin/deck", "PUT", json={
                    "pages": [{"id": "test", "name": "Fixture", "widgets": []}],
                    "automations": [{"id": "activity-threshold", "enabled": True,
                        "trigger": {"kind": "when", "conds": [
                            {"path": "activity.gaming_seconds", "op": ">", "value": 4}]},
                        "actions": [{"do": "flow.set", "name": "fixture_activity_runs", "op": "add", "value": 1}]}],
                })
                await wait_for(lambda m: m["current"]["status"] == "idle", seconds=23)
                await switch(second, "input")
                await wait_for(lambda m: m["current"]["category"] == "gaming")
                await asyncio.sleep(.8)
                runs = await req("/api/admin/automations/activity")
                matched = [item for item in runs["runs"] if item["id"] == "activity-threshold"]
                assert len(matched) == 1 and not matched[0]["errors"], runs
                events.append("game classification, native idle/resume, and a real edge-triggered gaming automation without SSE clients")
                hidden = await window("fixturehidden", "ACTIVITY_PRIVATE_RAW_TITLE")
                await wait_for(lambda m: m["current"]["status"] == "ready")
                await switch(hidden, "input")
                export = await req("/p/activity/export")
                exported = json.dumps(export)
                assert "fixturehidden" not in exported.lower() and "ACTIVITY_PRIVATE_RAW_TITLE" not in exported
                assert raw not in exported and "fixturegame" in exported.lower(), exported[:350]
                assert "compute.py -" not in [r[0] for r in sqlite3.connect(db_path).execute("SELECT file FROM activity_session")]
                assert "kind" in (await req("/p/activity/export?format=csv"))
                async with aiohttp.ClientSession(connector=aiohttp.TCPConnector(local_addr=("127.0.0.2", 0))) as screen:
                    shared = await req("/p/activity/metrics", client=screen)
                    assert "applications" in shared and shared["current"]["app"], shared
                    await req("/p/activity/export", expected=403, client=screen)
                    await req("/p/activity/delete", "POST", json={"all": True}, expected=403, client=screen)
                await req("/api/admin/plugin/activity", "PUT", json={"config": {"visibility": "local"}})
                for ip in ("127.0.0.2", "127.0.0.3"):
                    async with aiohttp.ClientSession(connector=aiohttp.TCPConnector(local_addr=(ip, 0))) as screen:
                        await req("/p/activity/metrics", expected=403, client=screen)
                        async with screen.get(base + "/api/events") as stream:
                            assert stream.status == 200
                            for _ in range(18):
                                line = await asyncio.wait_for(stream.content.readline(), 3)
                                if line.startswith(b"data:") and b'"vars"' in line:
                                    assert '"activity"' not in line.decode()
                                    break
                            else:
                                raise AssertionError("Initial state did not arrive.")
                await req("/api/admin/plugin/activity", "PUT", json={"config": {"visibility": "summary"}})
                async with aiohttp.ClientSession(connector=aiohttp.TCPConnector(local_addr=("127.0.0.2", 0))) as screen:
                    summary = await req("/p/activity/metrics", client=screen)
                    assert "screen" in summary and "applications" not in summary and "current" not in summary
                    await req("/p/activity/metrics?app=fixturegame", expected=403, client=screen)
                    await req("/p/activity/export", expected=403, client=screen)
                events.append("paired screens see widget data by default, never exports; local and totals-only modes verified")
                await stop(server)
                server = await start(data)
                persisted = await req("/p/activity/metrics")
                assert persisted["coding"] > 4 and persisted["gaming"] > 3 and persisted["idle"] > 0, persisted
                assert await req("/p/activity/delete", "POST", json={"all": True}) == {"ok": True}
                assert (await req("/p/activity/metrics"))["screen"] == 0
                await req("/api/admin/plugin/activity", "PUT", json={"enabled": False})
                await req("/p/activity/metrics", expected=404)
                last = db_path.stat().st_mtime_ns
                await switch(first)
                await asyncio.sleep(3)
                assert db_path.stat().st_mtime_ns == last
                await req("/api/admin/plugin/activity", "PUT", json={"enabled": True, "config": {"visibility": "local"}})
                await wait_for(lambda m: m["current"]["app"] == "Visual Studio Code")
                events.append("restart persisted totals; deletion, disable (no writes), re-enable all succeeded")
                actions = ["pause", "resume", "start_focus", "end_focus"]
                await req("/api/admin/deck", "PUT", json={
                    "pages": [{"id": "test", "name": "Fixture", "widgets": []}],
                    "profiles": [{"id": "game", "name": "Game", "trigger": "foreground", "apps": ["fixturegame"],
                                  "pages": ["test"]}],
                    "automations": [{"id": a, "enabled": False, "trigger": {"kind": "manual"},
                                     "actions": [{"do": "activity." + a}]} for a in actions],
                })
                async def action(name):
                    result = await req("/api/admin/automation/" + name + "/run", "POST")
                    assert not result["errors"], result

                await action("pause")
                assert (await req("/p/activity/metrics"))["current"]["status"] == "paused"
                await action("resume")
                await wait_for(lambda m: m["current"]["app"] == "Visual Studio Code")
                await action("start_focus")
                await asyncio.sleep(.8)
                await action("end_focus")
                assert (await req("/p/activity/metrics"))["focus_sessions"] == 1
                async with session.get(base + "/api/events") as stream:
                    assert stream.status == 200
                    await switch(second)
                    async with asyncio.timeout(7):
                        async for raw_line in stream.content:
                            if raw_line.startswith(b"data: "):
                                message = json.loads(raw_line[6:])
                                if isinstance(message, dict) and (message.get("system") or {}).get("focus") == "fixturegame":
                                    break
                        else:
                            raise AssertionError("Automatic-profile foreground state wasn't published.")
                events.append("pause/resume and manual focus actions; native foreground also reached automatic-profile state")
            finally:
                await stop(server)
                for proc in windows:
                    if proc.returncode is None:
                        proc.terminate()
                    await proc.wait()
        print(json.dumps({"result": "pass", "checks": events, "packaged": bool(os.environ.get("DASHHUB_TEST_EXE"))}, indent=2))


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--window":
        fixture_window(*sys.argv[2:])
    else:
        asyncio.run(run())
