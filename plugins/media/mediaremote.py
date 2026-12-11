"""Opt-in system-wide Now Playing on macOS through a small helper loaded into /usr/bin/perl.

Since macOS 15.4, MediaRemote (the private framework behind Control Center's Now Playing)
only answers Apple-signed processes. native/DashHubMedia.m is built into
libDashHubMedia.dylib with the app; /usr/bin/perl loads it with DynaLoader and runs it. The helper speaks JSON lines on stdin/stdout, pushes a line when the Now
Playing item changes, and exits when DashHub closes its stdin.

Because it relies on a private API that Apple can change or close, it only runs when the
user turns on the media extension's "System Now Playing helper" setting, and every failure
falls back to nowplaying-cli, then AppleScript. Import-safe and testable on every OS.

Build (done by packaging/dashhub-server.spec on macOS; for a source checkout run once):
    python plugins/media/mediaremote.py build
"""
import json
import math
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
SOURCE = HERE / "native" / "DashHubMedia.m"
DYLIB_NAME = "libDashHubMedia.dylib"
DYLIB = HERE / "native" / DYLIB_NAME
SYMBOL = "dashhub_media_run"
PERL = "/usr/bin/perl"
NAME = "mediaremote"
LOADER = ("require DynaLoader; my ($lib, $sym) = @ARGV; "
          "my $h = DynaLoader::dl_load_file($lib, 0) or die DynaLoader::dl_error(); "
          "my $f = DynaLoader::dl_find_symbol($h, $sym) or die \"missing $sym\"; "
          "DynaLoader::dl_install_xsub('main::run', $f); "
          "main::run();")
COMMANDS = {"toggle": "playpause", "stop": "pause", "next": "next", "prev": "prev"}
MAX_LINE = 16_000_000


def build(out=DYLIB, arch=None):
    """Compile the helper with the Xcode command line tools. Returns the dylib path."""
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    args = ["clang", "-dynamiclib", "-fobjc-arc", "-O2", "-Wall", "-mmacosx-version-min=11.0",
            "-framework", "Foundation", "-o", str(out), str(SOURCE)]
    if arch:
        args[1:1] = ["-arch", arch]
    subprocess.run(args, check=True)
    return out


class Helper:
    """One persistent helper process shared by reads and controls. Thread-safe; every method fails soft."""

    TTL = 10  # a cached reading is used this long between change notifications (a liveness check after that)
    TIMEOUT = 2

    def __init__(self, dylib=DYLIB, spawn=None, clock=time.monotonic):
        self.dylib = Path(dylib)
        self.spawn = spawn or self._spawn
        self.clock = clock
        self.lock = threading.Lock()
        self.proc = None
        self.sequence = 0
        self.waiters = {}
        self.cache = None
        self.cache_at = None
        self.retry_at = 0
        self.retry = 2
        self.refused = False  # MediaRemote said no: do not start it again in this session

    def usable(self):
        return sys.platform == "darwin" and self.dylib.is_file() and os.path.exists(PERL) and not self.refused

    def _spawn(self):
        env = {k: v for k, v in os.environ.items() if not k.startswith(("PERL", "DYLD_", "PYTHON"))}
        return subprocess.Popen([PERL, "-e", LOADER, str(self.dylib), SYMBOL], stdin=subprocess.PIPE,
                                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=env)

    def _ensure(self):
        """The running process, starting it if needed (with a growing pause after failures). Caller holds the lock."""
        if self.proc is not None and self.proc.poll() is None:
            return self.proc
        if self.proc is not None:
            self._lost()
        if not self.usable() or self.clock() < self.retry_at:
            return None
        try:
            self.proc = self.spawn()
        except OSError:
            self._lost()
            return None
        threading.Thread(target=self._reader, args=(self.proc,), name="dashhub-mediaremote", daemon=True).start()
        return self.proc

    def _lost(self):
        self.proc = None
        self.cache = self.cache_at = None
        self.retry_at = self.clock() + self.retry
        self.retry = min(self.retry * 2, 60)
        for event, box in self.waiters.values():
            box.append(None)
            event.set()
        self.waiters.clear()

    def _reader(self, proc):
        try:
            for raw in proc.stdout:
                if len(raw) > MAX_LINE:
                    continue
                try:
                    reply = json.loads(raw)
                except ValueError:
                    continue
                if isinstance(reply, dict):
                    self._reply(proc, reply)
        except (OSError, ValueError):
            pass
        finally:
            with self.lock:
                if self.proc is proc:
                    self._lost()

    def _reply(self, proc, reply):
        with self.lock:
            if self.proc is not proc:
                return
            if reply.get("available") is False:
                self.refused = True
            elif reply.get("available") is True:
                media = reply.get("media")
                self.cache, self.cache_at = (media if isinstance(media, dict) else None), self.clock()
                self.retry = 2
            waiter = self.waiters.pop(reply.get("sequence"), None)
            if waiter:
                waiter[1].append(reply)
                waiter[0].set()

    def request(self, command, value=None):
        """The helper's reply, or None when it is unavailable or did not answer in time."""
        with self.lock:
            proc = self._ensure()
            if proc is None:
                return None
            self.sequence += 1
            message = {"sequence": self.sequence, "command": command}
            if value is not None:
                message["value"] = value
            event, box = threading.Event(), []
            self.waiters[self.sequence] = (event, box)
            sequence = self.sequence
            try:
                proc.stdin.write((json.dumps(message) + "\n").encode())
                proc.stdin.flush()
            except (OSError, ValueError):
                self.waiters.pop(sequence, None)
                self._stop(proc)
                return None
        if not event.wait(self.TIMEOUT):
            with self.lock:
                self.waiters.pop(sequence, None)
                if self.proc is proc:
                    self._stop(proc)  # a stuck helper is replaced on the next request
            return None
        return box[0] if box else None

    def _stop(self, proc):
        try:
            proc.kill()
        except OSError:
            pass
        if self.proc is proc:
            self._lost()

    def media(self):
        """The Now Playing dict (adapter keys: title, artist, ..., playing, bundleIdentifier) or None.

        Raises RuntimeError when the helper cannot answer, so the caller falls back."""
        with self.lock:
            if self.proc is not None and self.proc.poll() is None and self.cache_at is not None \
                    and self.clock() - self.cache_at < self.TTL:
                return self.cache
        reply = self.request("get")
        if not reply or reply.get("available") is not True:
            raise RuntimeError("The Now Playing helper is not available")
        media = reply.get("media")
        return media if isinstance(media, dict) else None

    def control(self, command, value=None):
        reply = self.request(command, value)
        if not reply or not reply.get("ok"):
            raise RuntimeError("The Now Playing helper could not send the command")
        with self.lock:
            self.cache_at = None

    def close(self):
        with self.lock:
            proc = self.proc
            self.proc = None
        if proc is not None:
            try:
                proc.stdin.close()  # the helper exits on end of input
                proc.wait(timeout=2)
            except (OSError, ValueError, subprocess.TimeoutExpired):
                proc.kill()


class MediaRemoteSource:
    """Same interface as nowplaying.NowPlayingCli: read(), artwork(), command()."""

    def __init__(self, helper, nowplaying):
        self.helper, self.np = helper, nowplaying
        self.clock = nowplaying.Clock()
        self.art = None

    def usable(self):
        return self.helper.usable()

    def read(self):
        media = self.helper.media()
        info = self.np.parse_raw(json.dumps(media)) if media else None
        state = self.clock.state(info)
        if state:
            state["source"] = NAME
        self.art = (info or {}).get("artworkData") if state else None
        return state

    def artwork(self):
        return self.np.artwork(self.art) if self.art else None

    def command(self, operation, seconds=None):
        if operation == "seek":
            if seconds is None or not math.isfinite(seconds):
                raise ValueError("Invalid playback position")
            self.helper.control("seek", round(max(0.0, seconds) * 1000))
        else:
            self.helper.control(COMMANDS[operation])
        self.clock.key = None


def smoke(dylib=DYLIB):
    """Start the helper once and print its first answer (used by the macOS CI job)."""
    helper = Helper(dylib)
    helper.TIMEOUT = 10  # a cold CI runner can take seconds to start perl and load the frameworks
    if not helper.usable():
        raise SystemExit(f"{dylib} or {PERL} is missing")
    reply = helper.request("get")
    helper.close()
    if reply is None:
        run = subprocess.run([PERL, "-e", LOADER, str(dylib), SYMBOL], input=b'{"sequence":1,"command":"get"}\n',
                             capture_output=True, timeout=20)
        raise SystemExit(f"The helper did not answer (exit {run.returncode}): {run.stderr.decode(errors='replace')[-2000:]}")
    print(json.dumps({k: reply.get(k) for k in ("sequence", "available", "ok")}))
    print("media:", "none" if not reply.get("media") else "an item is playing")


if __name__ == "__main__":
    action = sys.argv[1] if len(sys.argv) > 1 else ""
    if action == "build":
        print(build(sys.argv[2] if len(sys.argv) > 2 else DYLIB))
    elif action == "smoke":
        smoke(sys.argv[2] if len(sys.argv) > 2 else DYLIB)
    else:
        raise SystemExit("usage: mediaremote.py build [OUT] | smoke [DYLIB]")
