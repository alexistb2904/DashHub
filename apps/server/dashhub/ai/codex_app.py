import asyncio
import json
import os
import shutil
import subprocess
import sys

from ..platform.xdg import clean_env


def executable():
    found = shutil.which("codex", path=clean_env().get("PATH")) if sys.platform == "darwin" else shutil.which("codex")
    if found:
        return found
    if sys.platform == "win32":
        candidates = [os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "OpenAI", "Codex", "bin", "codex.exe")]
    else:
        home = os.path.expanduser("~")
        candidates = [os.path.join(home, ".local", "bin", "codex"), os.path.join(home, ".npm-global", "bin", "codex"),
                      os.path.join(home, ".bun", "bin", "codex"), "/usr/local/bin/codex", "/opt/homebrew/bin/codex"]
    return next((app for app in candidates if os.path.isfile(app) and os.access(app, os.X_OK)), None)


async def call(method, params=None, timeout=25):
    exe = executable()
    if not exe:
        raise OSError("codex not found")
    flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
    proc = await asyncio.create_subprocess_exec(exe, "app-server", stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                                stderr=subprocess.DEVNULL, creationflags=flags, limit=4 << 20, env=clean_env())

    async def ask(request_id, name, body):
        proc.stdin.write((json.dumps({"id": request_id, "method": name, "params": body}) + "\n").encode())
        await proc.stdin.drain()
        while True:
            line = await proc.stdout.readline()
            if not line:
                raise RuntimeError("codex app-server closed")
            message = json.loads(line)
            if message.get("id") == request_id:
                if "error" in message:
                    raise RuntimeError(str(message["error"].get("message") or message["error"]))
                return message.get("result")

    async def run():
        await ask(1, "initialize", {"clientInfo": {"name": "dashhub", "title": "DashHub", "version": "1"}, "capabilities": None})
        proc.stdin.write(b'{"method":"initialized"}\n')
        return await ask(2, method, params or {})

    try:
        return await asyncio.wait_for(run(), timeout)
    finally:
        if proc.returncode is None:
            proc.kill()
        await proc.wait()
