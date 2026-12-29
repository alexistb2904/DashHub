"""Measure fresh DashHub processes on one host. Use a disposable graphical session."""
import argparse
import asyncio
import json
import os
import platform
import socket
import statistics
import sys
import tempfile
import time
from pathlib import Path

import aiohttp
import psutil

ROOT = Path(__file__).resolve().parents[3]


def port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


async def measure(root, mode, seconds):
    with tempfile.TemporaryDirectory(prefix="dashhub-activity-bench-") as temp:
        data, number = Path(temp), port()
        enabled = mode in ("essential", "standard", "advanced")
        (data / "settings.json").write_text(json.dumps({
            "port": number, "pc_ip": "127.0.0.1", "onboarded": True,
            "casts": [], "clients": [], "others": "none", "port_lock": True,
            "opted": ["activity"] if enabled else [],
        }))
        (data / "plugins").mkdir()
        (data / "plugins" / "activity.json").write_text(json.dumps({"mode": mode, "file_history": mode == "advanced"}))
        home = data / "home"
        home.mkdir()
        env = {**os.environ, "PYTHONPATH": str(next(p for p in (root / "apps/server", root / "server") if p.is_dir())), "DASHHUB_DATA": temp,
               "HOME": str(home), "USERPROFILE": str(home), "CODEX_HOME": str(home / ".codex"),
               "XDG_DATA_HOME": str(home / "data"), "XDG_CONFIG_HOME": str(home / "config")}
        proc = await asyncio.create_subprocess_exec(sys.executable, "-m", "dashhub", "--managed", cwd=root, env=env,
                                                     stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE)
        try:
            async with asyncio.timeout(30):
                while True:
                    line = await proc.stdout.readline()
                    if not line:
                        raise RuntimeError((data / "dashhub.log").read_text())
                    if line.startswith(b"DASHHUB ") and b'"ready"' in line:
                        break
            host = f"http://127.0.0.1:{number}"
            stats = psutil.Process(proc.pid)
            sizes = []
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=None)) as http:
                async def read_stream(index):
                    async with http.get(host + "/api/events") as response:
                        response.raise_for_status()
                        count = amount = 0
                        async for line in response.content:
                            count += line.startswith(b"event:")
                            amount += len(line)
                            sizes[index] = (count, amount)

                await asyncio.sleep(4)
                started = time.monotonic()
                ping, metrics, samples, streams = [], [], [], []
                before = stats.cpu_times()
                io_before = stats.io_counters() if hasattr(stats, "io_counters") else None
                context_before = stats.num_ctx_switches()
                prev, last = before.user + before.system, started
                while time.monotonic() - started < seconds:
                    if not streams and time.monotonic() - started >= seconds / 2:
                        sizes[:] = [(0, 0), (0, 0)]
                        streams = [asyncio.create_task(read_stream(i)) for i in range(len(sizes))]
                    mark = time.perf_counter()
                    async with http.get(host + "/api/ping") as response:
                        assert await response.text() == "ok"
                    ping.append((time.perf_counter() - mark) * 1000)
                    if enabled and streams:
                        mark = time.perf_counter()
                        async with http.get(host + "/p/activity/metrics?period=day") as response:
                            response.raise_for_status()
                            payload = await response.json()
                            assert "screen" in payload, payload
                        metrics.append((time.perf_counter() - mark) * 1000)
                    await asyncio.sleep(0.5)
                    now = time.monotonic()
                    times = stats.cpu_times()
                    current = times.user + times.system
                    samples.append(((current - prev) / (now - last) * 100, stats.memory_info().rss,
                                    stats.num_threads(), len(stats.children(recursive=True))))
                    prev, last = current, now
                for task in streams:
                    task.cancel()
                await asyncio.gather(*streams, return_exceptions=True)
            after = stats.cpu_times()
            io_after = stats.io_counters() if io_before else None
            switches = stats.num_ctx_switches()
            total = after.user + after.system - before.user - before.system
            elapsed = time.monotonic() - started
            db = data / "storage" / "activity.db"

            def result(values):
                if not values:
                    return None
                ordered = sorted(values)
                return {"median": round(statistics.median(ordered), 3),
                        "p95": round(ordered[min(len(ordered)-1, int(len(ordered)*.95))], 3)}

            return {
                "mode": mode, "seconds": round(elapsed, 2), "cpu_seconds": round(total, 4),
                "cpu_avg_pct_one_core": round(total / elapsed * 100, 4),
                "cpu_max_pct_one_core": round(max(r[0] for r in samples), 3),
                "rss_avg_mib": round(statistics.mean(r[1] for r in samples)/1048576, 3),
                "rss_min_mib": round(min(r[1] for r in samples)/1048576, 3),
                "rss_max_mib": round(max(r[1] for r in samples)/1048576, 3),
                "threads_max": max(r[2] for r in samples), "child_processes_max_sampled": max(r[3] for r in samples),
                "context_switches": sum(switches)-sum(context_before),
                "os_write_bytes": io_after.write_bytes - io_before.write_bytes if io_before else None,
                "db_bytes": db.stat().st_size if db.exists() else 0,
                "wal_bytes": db.with_name("activity.db-wal").stat().st_size if db.with_name("activity.db-wal").exists() else 0,
                "ping_ms": result(ping), "metrics_ms": result(metrics), "sse_two_clients": sizes,
            }
        finally:
            if proc.returncode is None:
                proc.stdin.write(b"quit\n")
                await proc.stdin.drain()
                try:
                    await asyncio.wait_for(proc.wait(), 10)
                except asyncio.TimeoutError:
                    proc.kill()
                    await proc.wait()


async def run(base, seconds):
    print(json.dumps({"platform": platform.platform(), "python": platform.python_version(),
                      "cpu_available": len(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else os.cpu_count(),
                      "ram": psutil.virtual_memory().total, "display": os.environ.get("DISPLAY", "headless")}), flush=True)
    for mode in ("baseline", "disabled", "essential", "standard", "advanced"):
        print(json.dumps(await measure(base if mode == "baseline" else ROOT, mode, seconds)), flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--baseline", required=True, type=Path, help="Checkout of the same main commit before Activity")
    cli.add_argument("--seconds", type=int, default=45)
    args = cli.parse_args()
    asyncio.run(run(args.baseline.resolve(), max(args.seconds, 8)))
