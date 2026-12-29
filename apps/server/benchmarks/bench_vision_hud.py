"""Opt-in real Vision smoke tests and benchmark on a disposable X11 display.

Example (never use a display containing real/private windows):
  DISPLAY=:101 ./venv/bin/python apps/server/benchmarks/bench_vision_hud.py --allow-isolated-display --json out.json
  DISPLAY=:101 ./venv/bin/python apps/server/benchmarks/bench_vision_hud.py --allow-isolated-display --server-cmd /path/to/packaged/executable --smoke-only
"""
from __future__ import annotations

import argparse
import asyncio
from collections import Counter
import json
import math
import os
from pathlib import Path
import shlex
import signal
import socket
import statistics
import subprocess
import sys
import tempfile
import threading
import time

import aiohttp
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageTk
import psutil
import tkinter as tk

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "apps/server"), str(ROOT / "apps/server/tests/screen_vision")]
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
PLUGIN = r'''
import asyncio
import time
from aiohttp import web
from dashhub.api import Plugin, action, field

class TestHud(Plugin):
    id = "PLUGIN_ID"
    name = "Synthetic HUD benchmark"
    opt_in = True
    settings = (field("vision_capture", "Capture isolated synthetic X11 display", kind="bool", default=False),)
    widgets = [{"type": "PLUGIN_ID.result", "label": "HUD result", "icon": "eye", "w": 3, "h": 2}]

    def routes(self):
        return [("POST", "read", self.read)]

    async def read(self, request):
        if request["role"] != "admin":
            raise web.HTTPForbidden()
        body = await request.json()
        t = time.perf_counter()
        try:
            if body.get("prepare"):
                await self.vision.prepare_ocr()
                return web.json_response({"prepared": True})
            if body.get("watch"):
                results = []
                gen = self.vision.watch(body["regions"], hz=10)
                try:
                    async with asyncio.timeout(3):
                        async for state in gen:
                            self.publish(state, "watch")
                            results.append(state)
                            if len(results) == 2:
                                break
                finally:
                    await gen.aclose()
                return web.json_response({"events": results})
            out = await self.vision.read(body["regions"], hz=body.get("hz", 20), monitor=body.get("monitor", 1))
            end = time.perf_counter()
            self.publish(out)
            return web.json_response({"state": out, "vision_ms": (end-t)*1000})
        except (ValueError, PermissionError, RuntimeError) as exc:
            return web.json_response({"error": str(exc), "type": type(exc).__name__}, status=422)

    @action("mark", "Mark synthetic automation trigger")
    async def mark(self):
        self.publish({"fired": True}, "automation")
'''
JS = """
const { html, state, registerWidget } = window.DashHub;
registerWidget("PLUGIN_ID.result", () => html`<div id="ocr-hud-test">${state.value?.PLUGIN_ID?.r0?.value ?? "Waiting"}</div>`);
"""

class Hud:
    RGB = (190, 53, 65)
    WORDS = ("READY", "RELOAD", "TARGET", "HOLD")

    def __init__(self):
        self.tk = tk.Tk()
        self.tk.title("DashHub synthetic game HUD — no private data")
        self.tk.overrideredirect(True)
        self.w, self.h = self.tk.winfo_screenwidth(), self.tk.winfo_screenheight()
        if self.w < 870 or self.h < 450:
            raise RuntimeError(f"Need at least an 870x450 virtual display, got {self.w}x{self.h}")
        self.tk.geometry(f"{self.w}x{self.h}+0+0")
        self.label = tk.Label(self.tk, borderwidth=0, highlightthickness=0, bg="black")
        self.label.pack()
        self.icon = Image.new("RGB", (36, 36), (14, 17, 26))
        pencil = ImageDraw.Draw(self.icon)
        pencil.polygon([(18, 3), (33, 18), (18, 33), (3, 18)], outline=(248, 226, 129), width=3)
        pencil.rectangle((15, 11, 20, 25), fill=(248, 226, 129))
        self.font = ImageFont.truetype(FONT, 28)
        self.canvas = Image.new("RGB", (self.w, self.h), (12, 16, 22))
        self.tk.update()

    def frame(self, kinds, shape, step, *, blur=0, contrast=False, resize=False):
        wide = shape == "large"
        rw, rh = (196, 128) if wide else (143, 57)
        x0, y0 = (45, 54) if resize else (25, 30)
        frame = self.canvas.copy()
        p = ImageDraw.Draw(frame)
        out, expected = {}, {}
        bg = (30, 58, 89) if contrast and step % 2 else (14, 17, 26)
        for i, kind in enumerate(kinds):
            x, y = x0 + (i % 4) * 207, y0 + (i // 4) * 147
            p.rectangle((x, y, x + rw, y + rh), fill=bg)
            fields = {}
            if kind == "color":
                expected_value = bool((step + i) % 2)
                p.rectangle((x, y, x + rw, y + rh), fill=self.RGB if expected_value else (31, 64, 193))
                fields = {"rgb": self.RGB, "tolerance": 10}
            elif kind == "gauge":
                p.rectangle((x, y, x + rw//2-1, y + rh), fill=self.RGB)
                expected_value = 50
                fields = {"rgb": self.RGB, "direction": "left-to-right"}
            elif kind == "template":
                expected_value = bool((step + i) % 2)
                if expected_value:
                    frame.paste(self.icon, (x + 12 + step % 7, y + 9))
                else:
                    p.ellipse((x + 10, y + 9, x + 43, y + 42), outline="white", width=3)
                fields = {"image": "icon.png"}
            elif kind == "digits":
                expected_value = (109 + step + i * 7) % 1000
                p.text((x+10, y+10), f"{expected_value:03}", fill=(247, 252, 247), font=self.font, stroke_width=0)
            else:
                expected_value = self.WORDS[(step + i) % len(self.WORDS)]
                p.text((x+9, y+10), expected_value, fill="white", font=self.font)
            rid = f"r{i}"
            out[rid] = {"kind": kind, "threshold": .80 if kind in ("color", "template") else .50,
                        "region": [x / self.w, y / self.h, rw / self.w, rh / self.h], **fields}
            expected[rid] = expected_value
        if blur:
            frame = frame.filter(ImageFilter.GaussianBlur(blur))
        if resize:
            self.tk.geometry(f"{self.w-6}x{self.h-8}+0+0")
        self.photo = ImageTk.PhotoImage(frame)
        self.label.configure(image=self.photo)
        self.tk.update()
        return out, expected

def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]

def write(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj))

def percentile(samples, ratio):
    return round(sorted(samples)[max(0, math.ceil(len(samples)*ratio)-1)], 3) if samples else None

def mean(samples):
    return round(statistics.mean(samples), 3) if samples else None

class Sampler:
    def __init__(self, process):
        self.proc = process
        self.stop = threading.Event()
        self.samples = []
        self.th = threading.Thread(target=self.sample, daemon=True)
        self.th.start()

    def sample(self):
        previous = {}
        last = time.monotonic()
        while not self.stop.wait(.20):
            now = time.monotonic()
            current, rss = {}, 0
            try:
                procs = [self.proc, *self.proc.children(recursive=True)]
            except psutil.Error:
                return
            for proc in procs:
                try:
                    t = proc.cpu_times()
                    current[proc.pid] = t.user+t.system
                    rss += proc.memory_info().rss
                except psutil.Error:
                    continue
            if previous:
                cpu = sum(max(0, t-previous.get(pid, t)) for pid, t in current.items()) / (now-last) * 100
                self.samples.append((cpu, rss/1048576))
            last, previous = now, current

    def close(self):
        self.stop.set()
        self.th.join()
        return self.samples

class Server:
    ids = ("hud_alpha", "hud_beta")
    def __init__(self, data, hud, args, wayland=False):
        self.port = free_port()
        self.url = f"http://127.0.0.1:{self.port}"
        self.data = data
        disabled = [p.name for p in (ROOT / "plugins").iterdir() if p.is_dir()]
        write(data / "settings.json", {"onboarded":True,"pc_ip":"127.0.0.1","port":self.port,"autostart":False,"opted":[],"disabled":disabled})
        write(data / "deck.json", {"pages":[{"id":"hud","name":"Synthetic HUD","widgets":[{"id":"hud-widget","type":"hud_alpha.result","x":0,"y":0,"w":3,"h":2}]}], "automations": [{"id":"vision-trigger", "name":"Synthetic HUD change",
            "trigger":{"kind":"change", "path":"hud_alpha.r0.value"}, "actions":[{"do":"hud_alpha.mark"}]}]})
        for pid in self.ids:
            folder = data / "extensions" / pid
            folder.mkdir(parents=True, exist_ok=True)
            (folder/"plugin.py").write_text(PLUGIN.replace("PLUGIN_ID",pid))
            (folder/"widget.js").write_text(JS.replace("PLUGIN_ID",pid))
            hud.icon.save(folder/"icon.png")
        env = os.environ.copy()
        env["DASHHUB_DATA"] = str(data)
        env["XDG_SESSION_TYPE"] = "wayland" if wayland else "x11"
        env.pop("WAYLAND_DISPLAY",None)
        if args.server_cmd:
            cmd = shlex.split(args.server_cmd)
        else:
            env["PYTHONPATH"] = str(ROOT / "apps" / "server")
            cmd = [sys.executable,"-m","dashhub"]
        self.started = time.perf_counter()
        logfile = (data/f"server-{time.time_ns()}.log").open("wb")
        self.proc = subprocess.Popen(cmd, cwd=ROOT, env=env, stdout=logfile, stderr=subprocess.STDOUT, start_new_session=True)
        logfile.close()
        self.ps = psutil.Process(self.proc.pid)

    async def ready(self, http):
        t = self.started
        while time.perf_counter()-t < 20:
            if self.proc.poll() is not None:
                raise RuntimeError(f"DashHub exited {self.proc.returncode}: {self.data}")
            try:
                await self.get(http,"/api/ping")
                return round((time.perf_counter()-t)*1000,3)
            except aiohttp.ClientError:
                await asyncio.sleep(.035)
        raise TimeoutError("DashHub did not start")

    def children(self):
        return self.ps.children(recursive=True)

    def vision_pids(self):
        result = []
        for proc in self.children():
            try:
                if ("multiprocessing.spawn" in " ".join(proc.cmdline()) or "--multiprocessing-fork" in proc.cmdline() or "--vision-worker" in proc.cmdline()
                        or Path(proc.cmdline()[0]).stem == "dashhub-ocr"):
                    result.append(proc.pid)
            except psutil.Error:
                pass
        return result

    async def get(self, http, url, json_result=False):
        async with http.get(self.url+url) as r:
            r.raise_for_status()
            return await (r.json() if json_result else r.text())

    async def post(self, http, url, body):
        async with http.post(self.url+url,json=body) as r:
            c = await r.text()
            return r.status, json.loads(c) if r.content_type == "application/json" else c

    async def enable(self, http, pid, enabled=True, capture=True):
        body = {"enabled": enabled}
        if enabled:
            body["config"] = {"vision_capture": capture}
        async with http.put(self.url+f"/api/admin/plugin/{pid}",json=body) as r:
            body = await r.text()
            assert r.status==200,(r.status,body)

    async def read(self, http, pid, regions, hz=20, monitor=1):
        return await self.post(http,f"/p/{pid}/read",{"regions":regions,"hz":hz,"monitor":monitor})

    def close(self):
        seen = self.children() if self.proc.poll() is None else []
        if self.proc.poll() is None:
            self.proc.send_signal(signal.SIGINT)
            try:
                self.proc.wait(8)
            except subprocess.TimeoutExpired:
                os.killpg(self.proc.pid,signal.SIGKILL)
                self.proc.wait()
        leaked = [p.pid for p in seen if p.is_running() and p.status() != psutil.STATUS_ZOMBIE]
        if leaked:
            os.killpg(self.proc.pid,signal.SIGKILL)
        return leaked

async def first_sse_state(http, server, predicate, budget=3):
    async with http.get(server.url+"/api/events") as r:
        r.raise_for_status()
        async with asyncio.timeout(budget):
            event = ""
            async for line in r.content:
                line = line.decode().rstrip()
                if line.startswith("event:"):
                    event = line[6:].strip()
                if event == "state" and line.startswith("data:"):
                    state = json.loads(line[5:])
                    if predicate(state):
                        return state
    raise AssertionError("SSE state predicate never matched")

async def measurement(hud, server, http, label, kinds, hz, shape, duration, concurrent=False):
    got, lat, internal, ping, ticks = Counter(), [], [], [], []
    start = time.monotonic()
    stop = start + duration
    watcher = Sampler(server.ps)
    async def pings():
        while time.monotonic()<stop:
            t = time.perf_counter()
            await server.get(http,"/api/ping")
            ping.append((time.perf_counter()-t)*1000)
            await asyncio.sleep(.05)
    async def load():
        idx = 0
        while time.monotonic()<stop:
            if not kinds:
                await asyncio.sleep(.1)
                continue
            specs, expected = hud.frame(kinds,shape,idx)
            targets = server.ids if concurrent else server.ids[:1]
            async def hit(pid):
                t = time.perf_counter()
                code, payload = await server.read(http,pid,specs,hz)
                lat.append((time.perf_counter()-t)*1000)
                ticks.append(time.monotonic())
                if code != 200:
                    got["request_errors"] += 1
                    return
                internal.append(payload["vision_ms"])
                for key, value in expected.items():
                    got["recognitions"] += 1
                    got["correct"] += payload["state"][key]["value"]==value
            await asyncio.gather(*(hit(pid) for pid in targets))
            idx += 1
    try:
        await asyncio.gather(pings(),load())
    finally:
        cpu_rss = watcher.close()
    wall = time.monotonic()-start
    cpu, rss = list(zip(*cpu_rss)) if cpu_rss else ([],[])
    return dict(case=label, requested_hz=hz if kinds else None, regions=len(kinds), shape=shape if kinds else None,
                plugins=2 if concurrent else (1 if kinds or label=="armed_idle" else 0), wall_s=round(wall,3),
                completed_hz=round(len(ticks)/wall,2), samples=len(lat), regions_correct=got["correct"],
                regions_total=got["recognitions"], errors=got["request_errors"],
                cpu_avg_pct=mean(cpu), cpu_max_pct=round(max(cpu),2) if cpu else None,
                rss_avg_mb=mean(rss), rss_max_mb=round(max(rss),2) if rss else None,
                latency_mean_ms=mean(lat), latency_p95_ms=percentile(lat,.95), latency_p99_ms=percentile(lat,.99),
                vision_mean_ms=mean(internal), ping_n=len(ping), ping_mean_ms=mean(ping),ping_p95_ms=percentile(ping,.95),ping_p99_ms=percentile(ping,.99))

def output(report,args):
    if args.json:
        Path(args.json).write_text(json.dumps(report,indent=2))

async def run(hud,root,args):
    data = root/"app"
    cache = data/"external-plugins"/"ocr"
    report = {"resolution":[hud.w,hud.h],"startup_ms":[], "tests":{},"matrix":[]}
    def check(test,value):
        report["tests"][test] = value
        print(f"{test}: {value}",flush=True)
        output(report,args)
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=130)) as http:
        server = Server(data,hud,args)
        try:
            report["startup_ms"].append(await server.ready(http))
            check("startup_without_models_or_worker",not cache.exists() and not server.vision_pids())
            specs,_ = hud.frame(["color"],"small",1)
            code,_ = await server.read(http,server.ids[0],specs)
            check("extension_disabled",code==404)
            if not args.smoke_only:
                report["matrix"].append(await measurement(hud,server,http,"baseline",[],0,"small",3))
            if args.baseline_only:
                return report
            await server.enable(http,server.ids[0],capture=False)
            code,err = await server.read(http,server.ids[0],specs)
            check("permission_denied_before_capture",code==422 and err["type"]=="PermissionError" and not server.vision_pids())
            await server.enable(http,server.ids[0])
            if not args.smoke_only:
                report["matrix"].append(await measurement(hud,server,http,"armed_idle",[],0,"small",3))
            check("armed_idle_without_worker_or_models",not cache.exists() and not server.vision_pids())
            specs,truth = hud.frame(["color","template"],"small",2)
            code,res = await server.read(http,server.ids[0],specs)
            check("real_x11_color_and_icon",code==200 and all(res["state"][k]["value"]==v for k,v in truth.items()))
            check("color_icon_never_needs_models",not cache.exists())
            sample_specs, _ = hud.frame(["gauge"], "small", 2)
            result_code, calibration = await server.post(http, "/api/admin/vision/calibrate", {
                "monitor": 1, "mode": "gauge", "region": sample_specs["r0"]["region"], "rgb": list(hud.RGB),
            })
            check("calibration_real_gauge", result_code == 200 and 48 <= calibration["result"]["value"] <= 52)
            missing_specs, _ = hud.frame(["digits"], "small", 3)
            code, err = await server.read(http, server.ids[0], missing_specs)
            check("missing_ocr_does_not_download", code == 422 and err.get("type") == "OCRPackRequired" and not cache.exists())
            if args.non_ocr_only or not args.ocr_assets:
                for kind in (() if args.smoke_only else ("color", "template")):
                    for hz in args.rates:
                        report["matrix"].append(await measurement(hud,server,http,kind+"_without_ocr", [kind]*8,hz,"small",args.seconds))
                        output(report,args)
                check("non_ocr_matrix_no_models",not cache.exists())
                return report
            from vision_test_fixture import seed_signed_pack
            cache_start = time.monotonic()
            await asyncio.to_thread(seed_signed_pack, data, args.ocr_assets)
            report["verified_pack_fixture_ms"] = round((time.monotonic()-cache_start)*1000,3)
            specs,truth = hud.frame(["digits","ocr","color","template"],"small",3)
            t = time.monotonic()
            code,res = await server.read(http,server.ids[0],specs)
            report["cold_ocr_ms"] = round((time.monotonic()-t)*1000,3)
            check("real_x11_digits_text_multi_region",code==200 and all(res["state"][k]["value"]==v for k,v in truth.items()))
            if code!=200:
                check("first_ocr_error",res)
            check("models_cached",len(list(cache.glob("**/*.onnx")))==3)
            await server.enable(http,server.ids[1])
            specs,truth = hud.frame(["digits","ocr","color","template"],"small",4)
            r = await asyncio.gather(*(server.read(http,pid,specs) for pid in server.ids))
            check("two_real_extensions_concurrent",all(code==200 and all(res["state"][k]["value"]==v for k,v in truth.items()) for code,res in r))
            manifest = await server.get(http,"/api/manifest",True)
            widget_loaded = "hud_alpha.result" in await server.get(http,"/ext/hud_alpha/widget.js")
            state = await first_sse_state(http,server,lambda s:"hud_alpha" in s)
            check("widget_declaration_and_sse_value",widget_loaded and "hud_alpha.result" in json.dumps(manifest) and state["hud_alpha"]["r0"]["value"]==truth["r0"])
            await asyncio.sleep(3.2)
            before = len((await server.get(http,"/api/admin/automations/activity",True))["runs"])
            specs,truth = hud.frame(["digits"],"small",18)
            await server.read(http,server.ids[0],specs)
            for _ in range(20):
                acts = await server.get(http,"/api/admin/automations/activity",True)
                if len(acts["runs"])>before:
                    break
                await asyncio.sleep(.1)
            try:
                state = await first_sse_state(http,server,lambda s:"hud_alpha_automation" in s)
            except TimeoutError:
                state = {}
            check("automation_from_hud_state_change",len(acts["runs"])>before and acts["runs"][0]["source"]=="trigger" and acts["runs"][0]["errors"]==[] and state.get("hud_alpha_automation",{}).get("fired"))
            for name,blur,contrast,resize in [("blur_1px",1,False,False),("variable_background",0,True,False),("resize_window",0,True,True)]:
                wrong=0
                for n in range(4):
                    specs,truth=hud.frame(["digits","ocr"],"large",51+n,blur=blur,contrast=contrast,resize=resize)
                    code,res=await server.read(http,server.ids[0],specs)
                    wrong+=sum(code!=200 or res["state"][k]["value"]!=v for k,v in truth.items())
                check(name,{"correct":8-wrong,"total":8})
            code,res=await server.read(http,server.ids[0],specs,monitor=32)
            check("unavailable_monitor",code==422 and "display" in res["error"].lower())
            specs,_ = hud.frame(["color"],"small",2)
            watch=asyncio.create_task(server.post(http,"/p/hud_alpha/read",{"regions":specs,"watch":True}))
            await first_sse_state(http,server,lambda s:"hud_alpha_watch" in s)
            await asyncio.sleep(.2)
            suppressed = not watch.done()
            hud.frame(["color"],"small",3)
            code,events = await watch
            check("watch_emits_changes_only",suppressed and code==200 and [e["r0"]["value"] for e in events["events"]]==[False,True])
            if not args.smoke_only:
                scenarios=[("color",["color"],False),("template",["template"],False),("digits",["digits"],False),("text",["ocr"],False),
                    ("mixed_2_plugins",["digits","ocr","color","template"],True)]
                for label,kinds,concurrent in scenarios:
                    for shape,regions in [("small",1),("large",4),("small",8)]:
                        if concurrent and regions==1:
                            continue
                        kinds2=(kinds*regions)[:regions]
                        for hz in args.rates:
                            row=await measurement(hud,server,http,label,kinds2,hz,shape,args.seconds,concurrent)
                            report["matrix"].append(row)
                            output(report,args)
                            print(label,shape,regions,hz,row["completed_hz"],row["regions_correct"],row["regions_total"],flush=True)
            started=time.monotonic()
            vision=server.vision_pids()
            def rss():
                total = 0
                for proc in [server.ps, *server.children()]:
                    try:
                        total += proc.memory_info().rss
                    except psutil.Error:
                        continue
                return round(total / 1048576,3)
            rss_before = rss()
            for pid in server.ids:
                await server.enable(http,pid,enabled=False)
            while vision and time.monotonic()-started < 15 and any(psutil.pid_exists(p) for p in vision):
                await asyncio.sleep(.05)
            check("idle_worker_exit",{"worker_pids":vision,"elapsed_from_disable_s":round(time.monotonic()-started,3),"gone":bool(vision) and not any(psutil.pid_exists(p) for p in vision),
                                      "rss_before_mib":rss_before,"rss_after_mib":rss()})
            if not args.baseline_only:
                await server.enable(http,server.ids[0])
                specs,_ = hud.frame(["color"],"small",1)
                code,_ = await server.read(http,server.ids[0],specs)
                check("active_worker_before_server_exit",code==200 and bool(server.vision_pids()))
        finally:
            check("no_orphans_on_server_exit",not server.close())
        if args.wayland:
            server = Server(root/"wayland",hud,args,wayland=True)
            try:
                await server.ready(http)
                await server.enable(http,server.ids[0])
                specs,_ = hud.frame(["color"],"small",1)
                code,res = await server.read(http,server.ids[0],specs)
                check("wayland_reported_without_server_crash",code==422 and "wayland" in res["error"].lower() and await server.get(http,"/api/ping")=="ok")
                t=time.monotonic()
                vision=server.vision_pids()
                while any(psutil.pid_exists(p) for p in vision) and time.monotonic()-t<15:
                    await asyncio.sleep(.1)
                check("wayland_worker_exits",not any(psutil.pid_exists(p) for p in vision))
            finally:
                check("wayland_no_orphans",not server.close())
    return report

def cli():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--allow-isolated-display",action="store_true",required=True)
    p.add_argument("--seconds",type=float,default=3)
    p.add_argument("--rates",type=float,nargs="+",default=[1,2,5,10,20])
    p.add_argument("--smoke-only",action="store_true")
    p.add_argument("--baseline-only",action="store_true")
    p.add_argument("--non-ocr-only",action="store_true",help="measure color/icon with a worker that has never loaded OCR")
    p.add_argument("--wayland",action="store_true",help="also simulate Wayland environment variables (not a real Wayland compositor)")
    p.add_argument("--json")
    p.add_argument("--ocr-assets", help="directory with signed release assets matching the configured test public key and version")
    p.add_argument("--data",help="retain logs/test files in this new empty directory")
    p.add_argument("--server-cmd",help="quoted full command; default is Python -m dashhub")
    args=p.parse_args()
    with tempfile.TemporaryDirectory(prefix="dashhub-vision-test-") as tmp:
        root=Path(args.data or tmp).resolve()
        root.mkdir(parents=True,exist_ok=True)
        if any(root.iterdir()):
            p.error("--data must be empty")
        hud=Hud()
        try:
            report=asyncio.run(run(hud,root,args))
            output(report,args)
        finally:
            hud.tk.destroy()

if __name__=="__main__":
    cli()
