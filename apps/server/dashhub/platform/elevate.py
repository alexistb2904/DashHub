import asyncio
import base64
import ctypes
import os
import secrets
import subprocess
import sys

from ..core import i18n
from . import xdg
from ..dashboard.deck import all_actions

WINDOWS = sys.platform == "win32"
HELPER_PS = """
$c = New-Object Net.Sockets.TcpClient('127.0.0.1', PORT)
$s = $c.GetStream()
$w = New-Object IO.StreamWriter($s)
$w.WriteLine('TOKEN')
$w.Flush()
$r = New-Object IO.StreamReader($s)
while ($null -ne ($l = $r.ReadLine())) {
  $cmd = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($l))
  Start-Process -WindowStyle Hidden $env:ComSpec -ArgumentList ('/c "' + $cmd + '"')
}
"""
HELPER_SH = 'while IFS= read -r l; do c=$(printf %s "$l" | base64 -d) && sh -c "$c" </dev/null >/dev/null 2>&1 & done'

_helper = None
_tried = False
_task = None


def is_admin():
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin()) if WINDOWS else os.geteuid() == 0
    except Exception:
        return False


def wanted(deck):
    return any(a.get("do") == "windows.command" and a.get("admin") and not a.get("off") for a in all_actions(deck))


# One prompt per run, as soon as the deck holds an admin command. A refused prompt is not asked again: each press asks instead.
def watch(deck):
    global _tried, _task
    if _tried or not wanted(deck) or is_admin():
        return
    _tried = True
    _task = asyncio.get_running_loop().create_task(_start_windows() if WINDOWS else _start_linux())


async def run(cmd):
    if _helper and await _helper(base64.b64encode(cmd.encode()) + b"\n"):
        return
    if WINDOWS:
        if not await asyncio.to_thread(_runas, os.environ.get("COMSPEC", "cmd.exe"), f'/c "{cmd}"'):
            raise PermissionError(i18n.t("core.administrator_rights_were_refused"))
        return
    pkexec = xdg.which("pkexec")
    if not pkexec:
        raise RuntimeError(i18n.t("core.pkexec_is_needed_to_run_as"))
    xdg.spawn([pkexec, "/bin/sh", "-c", cmd])


def _runas(exe, args):
    return ctypes.windll.shell32.ShellExecuteW(None, "runas", exe, args, None, 0) > 32


async def _start_windows():
    global _helper
    token = secrets.token_hex(16).encode()
    got = asyncio.get_running_loop().create_future()

    async def accept(reader, writer):
        try:
            ok = (await asyncio.wait_for(reader.readline(), 5)).strip() == token
        except (asyncio.TimeoutError, OSError):
            ok = False
        if ok and not got.done():
            got.set_result((reader, writer))
        else:
            writer.close()

    server = await asyncio.start_server(accept, "127.0.0.1", 0)
    try:
        script = HELPER_PS.replace("PORT", str(server.sockets[0].getsockname()[1])).replace("TOKEN", token.decode())
        encoded = base64.b64encode(script.encode("utf-16-le")).decode()
        if not await asyncio.to_thread(_runas, "powershell.exe", f"-NoProfile -NonInteractive -WindowStyle Hidden -EncodedCommand {encoded}"):
            return
        reader, writer = await asyncio.wait_for(got, 30)
    except (asyncio.TimeoutError, OSError):
        return
    finally:
        server.close()

    async def send(line):
        if writer.is_closing():
            return False
        writer.write(line)
        try:
            await writer.drain()
        except OSError:
            return False
        return True

    _helper = send
    await reader.read()
    _helper = None


async def _start_linux():
    global _helper
    pkexec = xdg.which("pkexec")
    if not pkexec:
        return
    proc = await asyncio.create_subprocess_exec(pkexec, "/bin/sh", "-c", HELPER_SH, stdin=subprocess.PIPE,
                                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=xdg.clean_env())

    async def send(line):
        if proc.returncode is not None:
            return False
        proc.stdin.write(line)
        try:
            await proc.stdin.drain()
        except (BrokenPipeError, ConnectionResetError):
            return False
        return True

    _helper = send
    await proc.wait()
    _helper = None
