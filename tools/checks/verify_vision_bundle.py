"""Opt-in end-to-end test of the PyInstaller server on an isolated X11 display.

Usage: python tools/checks/verify_vision_bundle.py --isolated-display --ocr-assets PATH /path/to/dashhub-server
Needs an X11 test display, tkinter, aiohttp, Pillow and psutil. The HUD is synthetic;
an optional, signed test asset is installed into a temp directory after the lean checks.
"""
import argparse
import asyncio
import base64
import io
import json
import os
from pathlib import Path
import tempfile
import sys
import time

import aiohttp
from PIL import Image, ImageDraw, ImageFont, ImageTk
import psutil
import tkinter as tk

PLUGIN = '''import asyncio
from dashhub.api import Plugin, action, field

class HUD(Plugin):
    id = ID
    name = ID
    opt_in = True
    settings = (field("vision_capture", "Screen capture", kind="bool", default=False),
                field("regions", "Test regions"))

    async def start(self):
        self.task = asyncio.create_task(self.run_hud())

    async def stop(self):
        self.task.cancel()
        await asyncio.gather(self.task, return_exceptions=True)

    async def run_hud(self):
        while True:
            if self.config.get("vision_capture"):
                try:
                    state = await self.vision.read(self.config["regions"], monitor=MONITOR, hz=self.config.get("hz", 10))
                    self.publish({k: v["value"] for k, v in state.items()})
                except Exception as exc:
                    self.publish({"error": str(exc)})
                    await asyncio.sleep(.2)
            else:
                await asyncio.sleep(.02)

    @action("confirm", "Record HUD automation")
    async def confirm(self, **params):
        self.host.set_var("hud_confirmation", True)
'''


def write_json(path, obj):
    path.write_text(json.dumps(obj), encoding="utf-8")


class HUD:
    def __init__(self):
        self.root = tk.Tk()
        self.root.title("DashHub synthetic test HUD")
        self.root.geometry("480x260+40+40")
        self.root.overrideredirect(True)
        self.canvas = tk.Canvas(self.root, width=480, height=260, highlightthickness=0)
        self.canvas.pack()
        self.icon = Image.new("RGB", (25, 25), "#101922")
        draw = ImageDraw.Draw(self.icon)
        draw.polygon([(2, 14), (9, 3), (16, 11), (23, 8), (17, 23), (12, 16), (4, 22)], fill="white")
        self.paint()
        self.dims = self.root.winfo_screenwidth(), self.root.winfo_screenheight()

    def paint(self, score=123, word="FLIGHT READY", alternate=False):
        frame = Image.new("RGB", (480, 260), "#101922")
        draw = ImageDraw.Draw(frame)
        draw.rectangle((0, 0, 379, 130), fill="white")
        font = ImageFont.load_default(size=46)
        draw.text((10, 0), str(score), fill="black", font=font)
        draw.text((12, 62), word, fill="black", font=font)
        draw.rectangle((12, 151, 105, 223), fill="#0022ff" if alternate else "#ff0000")
        if not alternate:
            frame.paste(self.icon, (160, 170))
        self.img = ImageTk.PhotoImage(frame)
        self.canvas.delete("all")
        self.canvas.create_image(0, 0, anchor="nw", image=self.img)
        self.root.update()

    def regions(self):
        w, h = self.dims
        cx, cy = self.canvas.winfo_rootx(), self.canvas.winfo_rooty()
        def region(x, y, rw, rh):
            return [(cx+x)/w, (cy+y)/h, rw/w, rh/h]
        return {
            "red": {"kind":"color", "region":region(20, 162, 50, 45), "rgb":[255, 0, 0], "threshold":.95},
            "icon": {"kind":"template", "region":region(130, 144, 90, 85), "image":"icon.png", "threshold":.95},
            "score": {"kind":"digits", "region":region(1, 0, 174, 60), "threshold":.50},
            "name": {"kind":"ocr", "region":region(0, 60, 350, 65), "threshold":.50},
        }


async def start(exe, folder, http, env=None, extra=()):
    start = time.perf_counter()
    proc = await asyncio.create_subprocess_exec(*exe, "--managed", "--data", str(folder), *extra,
        stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT, env=env)
    async def stop():
        if proc.returncode is None:
            proc.stdin.write(b"quit\n")
            await proc.stdin.drain()
        out, _ = await asyncio.wait_for(proc.communicate(), timeout=20)
        assert proc.returncode == 0, out.decode(errors="replace")
        return out
    try:
        # Managed mode emits ready once serving; include executable startup in timing.
        while True:
            line = await asyncio.wait_for(proc.stdout.readline(), timeout=20)
            if not line:
                log = folder / "dashhub.log"
                details = log.read_text(encoding="utf-8")[-5000:] if log.exists() else ""
                raise RuntimeError(f"DashHub exited before it emitted ready: {details}")
            if line.startswith(b"DASHHUB "):
                event = json.loads(line[8:])
                if event.get("event") == "ready":
                    port = event["port"]
                    break
        base = f"http://127.0.0.1:{port}"
        async with http.get(base + "/api/ping") as res:
            assert await res.text() == "ok"
        return proc, base, stop, (time.perf_counter()-start)*1000
    except BaseException:
        if proc.returncode is None:
            proc.kill()
        await proc.communicate()
        raise


async def wait_state(http, url, key, expected, timeout=15):
    last = None
    try:
        async with http.get(url+"/api/events", timeout=aiohttp.ClientTimeout(total=timeout)) as res:
            event = ""
            async for line in res.content:
                if line.startswith(b"event:"):
                    event = line[6:].strip().decode()
                elif line.startswith(b"data:") and event == "state":
                    state = json.loads(line[5:]).get(key)
                    if state and "error" in state:
                        raise RuntimeError(state["error"])
                    if state:
                        last = {k: state.get(k) for k in expected}
                        if last == expected:
                            return state
    except TimeoutError:
        pass
    raise AssertionError(f"Expected state {key}: {expected!r}; last seen: {last!r}")


def live_children(pid):
    return [p for p in psutil.Process(pid).children(recursive=True) if p.is_running()]


def workers_of(pid):
    workers = []
    for proc in live_children(pid):
        try:
            args = proc.cmdline()
            if args and (
                "--multiprocessing-fork" in args[1:]
                or (Path(args[0]).stem == "dashhub-server" and args[1:] == ["--vision-worker"])
                or Path(args[0]).stem == "dashhub-ocr"
            ):
                workers.append(proc)
        except psutil.NoSuchProcess:
            pass
    return workers


async def run(exe, folder, hud, assets, monitor=1):
    for name in ("hudcolour", "hudocr"):
        ext = folder/"extensions"/name
        ext.mkdir(parents=True)
        (ext/"plugin.py").write_text(f"ID = {name!r}\nMONITOR = {monitor}\n{PLUGIN}", encoding="utf-8")
        hud.icon.save(ext/"icon.png")
    write_json(folder/"settings.json", {"port": 8765, "pc_ip": "127.0.0.1", "hub_ip": "", "casts": [],
            "onboarded": True, "autostart": False, "language": "en", "opted": []})
    write_json(folder/"deck.json", {"pages":[{"id":"hud","widgets":[]}], "checks":"fast", "automations":[{
        "id":"watch-hud", "enabled":True, "trigger":{"kind":"change","path":"hudcolour.red"},
        "actions":[{"do":"hudcolour.confirm"}]}]})
    models = folder/"external-plugins"/"ocr"
    regions = hud.regions()
    async with aiohttp.ClientSession() as http:
        async def set_plugin(base, plugin, enabled, config=None):
            data={"enabled": enabled}
            if config is not None:
                data["config"] = {"vision_capture":True, "regions":config}
            async with http.put(base+"/api/admin/plugin/"+plugin, json=data) as res:
                assert res.status==200, (res.status, await res.text())
        p, base, stop, ready = await start(exe, folder, http)
        pid = p.pid
        try:
            async with http.get(base+"/edit") as res:
                assert res.status == 200 and "<html" in (await res.text()).lower()
            assert not models.exists() and not workers_of(pid)
            print(f"Fresh startup to HTTP: {ready:.1f} ms; no models/children, /edit served", flush=True)
            async with http.post(base+"/api/admin/vision/preview", json={"monitor": monitor}) as res:
                assert res.status == 200, await res.text()
                body = await res.json()
                assert res.headers["Cache-Control"] == "no-store"
                assert (body["width"], body["height"]) == hud.dims
                header, encoded = body["image"].split(",", 1)
                assert header == "data:image/jpeg;base64"
                with Image.open(io.BytesIO(base64.b64decode(encoded, validate=True))) as preview:
                    assert preview.format == "JPEG" and preview.width <= 960 and preview.height <= 600
                    x, y, w, h = regions["red"]["region"]
                    r, g, b = preview.getpixel((int((x + w/2)*preview.width), int((y + h/2)*preview.height)))
                    assert r > 200 and g < 50 and b < 50, (r, g, b)
            assert not models.exists() and (sys.platform == "darwin" or not workers_of(pid))
            print("Packaged Vision rendered the expected JPEG preview without an OCR pack", flush=True)
            # The packaged Vision worker has a 25 s pipe timeout. A shorter
            # SSE watchdog masks its actual initialization/capture error on a
            # slower runner. Probe it directly first with the known HUD region.
            probe = {**regions["red"], "mode": "color", "monitor": monitor}
            async with http.post(base+"/api/admin/vision/calibrate", json=probe,
                                 timeout=aiohttp.ClientTimeout(total=45)) as res:
                message = await res.text()
                assert res.status == 200, f"Packaged Vision calibration: HTTP {res.status}: {message}"
                result = json.loads(message)["result"]
                assert result["value"] is True, f"Packaged Vision did not read the known HUD square: {result!r}"
            print("Packaged Vision calibration returned the expected synthetic color", flush=True)
            await set_plugin(base,"hudcolour",True,{k:regions[k] for k in ("red","icon")})
            await wait_state(http,base,"hudcolour",{"red":True,"icon":True},timeout=45)
            assert not models.exists()
            print("Color and icon from the synthetic desktop through extension + SSE; no models", flush=True)
            if not assets:
                return
            server = Path(__file__).resolve().parents[2] / "apps" / "server"
            sys.path[:0] = [str(server), str(server / "tests" / "screen_vision")]
            from vision_test_fixture import seed_signed_pack
            marker = await asyncio.to_thread(seed_signed_pack, folder, assets)
            await set_plugin(base,"hudocr",True,{k:regions[k] for k in ("score","name")})
            await wait_state(http,base,"hudocr",{"score":123,"name":"FLIGHT READY"},timeout=30)
            weights = list(models.rglob("*.onnx"))
            assert len(weights) == 3 and marker.is_file()
            stamp = marker.stat().st_mtime_ns
            await asyncio.sleep(3.5)  # Automation first-pass baseline.
            hud.paint(456, "LANDING", alternate=True)
            await asyncio.gather(wait_state(http,base,"hudocr",{"score":456,"name":"LANDING"}),
                wait_state(http,base,"hudcolour",{"red":False,"icon":False}))
            await wait_state(http,base,"vars",{"hud_confirmation":True})
            async with http.get(base+"/api/admin/automations/activity") as res:
                runs=(await res.json())["runs"]
                assert any(r["id"]=="watch-hud" and not r["errors"] for r in runs),runs
            assert stamp == marker.stat().st_mtime_ns
            workers = workers_of(pid)
            assert len(workers)==2,[(p.pid,p.cmdline()) for p in live_children(pid)]
            print("Simultaneous extensions; changing OCR and icons; automation + SSE; no cache rewrite", flush=True)
            await set_plugin(base,"hudocr",False)
            t=time.perf_counter()
            await set_plugin(base,"hudcolour",False)
            while any(w.is_running() for w in workers) and time.perf_counter()-t<15:
                await asyncio.sleep(.05)
            idle=time.perf_counter()-t
            # Turning the extension off during a reading ends the worker at once; otherwise it leaves after its idle delay.
            assert idle < 1 or 11.6 <= idle <= 14, idle
            print(f"Vision child exited after disable in {idle:.3f}s", flush=True)
        finally:
            out=await stop()
        assert not any(x.is_running() for x in workers),out
        env={**os.environ,"HTTPS_PROXY":"http://127.0.0.1:1","https_proxy":"http://127.0.0.1:1","NO_PROXY":"","no_proxy":""}
        p,base,stop,_=await start(exe,folder,http,env)
        shutdown_children=[]
        try:
            await set_plugin(base,"hudocr",True,{k:regions[k] for k in ("score","name")})
            await wait_state(http,base,"hudocr",{"score":456,"name":"LANDING"})
            assert stamp == marker.stat().st_mtime_ns
            print("Restart with deliberately unreachable HTTPS proxy: cached OCR succeeds", flush=True)
            shutdown_children=live_children(p.pid)
        finally:
            await stop()
        assert all(not x.is_running() for x in shutdown_children), shutdown_children
        print("Managed shutdown leaves no child process", flush=True)


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--isolated-display", action="store_true", required=True,
                        help="confirm DISPLAY is a dedicated test screen showing no real user data")
    parser.add_argument("--ocr-assets", help="signed release assets from a matching test build")
    parser.add_argument("command", nargs="+", help="bundle executable")
    args=parser.parse_args()
    hud=HUD()
    try:
        with tempfile.TemporaryDirectory(prefix="dashhub-vision-hud-") as path:
            asyncio.run(run(args.command,Path(path),hud,args.ocr_assets))
    finally:
        hud.root.destroy()
