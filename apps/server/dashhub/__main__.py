import faulthandler
import os
import shutil
import sys
import threading
import time

from .core.paths import FROZEN, LOG


LIMIT = 1_000_000
KEEP_OLD = 14 * 86400


class Stamped:
    def __init__(self, file, old=None):
        self.file = file
        self.old = old
        self.fresh = True
        self.size = os.fstat(file.fileno()).st_size
        self.lock = threading.RLock()

    def write(self, text):
        with self.lock:
            for line in text.splitlines(keepends=True):
                if self.fresh:
                    self.file.write(time.strftime("%Y-%m-%d %H:%M:%S "))
                    self.size += 20
                self.file.write(line)
                self.fresh = line.endswith("\n")
            self.size += len(text)
            if self.old and self.fresh and self.size > LIMIT:
                self.turn()
        return len(text)

    def turn(self):
        # Copied then emptied in place: faulthandler writes to this same handle, and Windows will not rename an open file.
        try:
            self.file.flush()
            # The Clear button of the editor empties the file without this counter.
            self.size = os.fstat(self.file.fileno()).st_size
            if self.size <= LIMIT:
                return
            shutil.copyfile(self.file.name, self.old)
            self.file.truncate(0)
        except OSError:
            pass
        self.size = 0

    def __getattr__(self, name):
        return getattr(self.file, name)


def run_script():
    import runpy

    from .core.paths import PLUGINS

    i = sys.argv.index("--script")
    path = (PLUGINS / sys.argv[i + 1]).resolve()
    if PLUGINS.resolve() not in path.parents or path.suffix != ".py" or not path.is_file():
        sys.exit(f"Unknown script: {sys.argv[i + 1]}")
    sys.argv = [str(path), *sys.argv[i + 2:]]
    runpy.run_path(str(path), run_name="__main__")


def admin_command(args):
    from .hosting.admin_auth import AdminAuth
    from .core.paths import DATA

    auth = AdminAuth(DATA / "server" / "admin.json")
    if args[:1] == ["reset"]:
        code = auth.reset()
        path = DATA / "server" / "setup-code.txt"
        path.write_text(code + "\n", "ascii")
        path.chmod(0o600)
        print(f"The editor's password and sessions are erased. Setup code: {code}")
        print("Open the editor and enter this code to choose a new password. No restart needed.")
        return 0
    if args[:1] == ["sessions"]:
        auth.close_all()
        print("Every signed-in browser is signed out.")
        return 0
    print("Usage: python -m dashhub --server admin reset | sessions")
    return 2


def main():
    if FROZEN:
        from multiprocessing import freeze_support

        freeze_support()
    if sys.argv[1:] == ["--vision-worker"]:
        from .screen_vision.worker import run_stdio

        return run_stdio()
    if "--bluetooth-worker" in sys.argv:
        from .platform.macos.rfcomm import main as bluetooth_worker

        return bluetooth_worker(sys.argv[sys.argv.index("--bluetooth-worker") + 1])
    if "--script" in sys.argv:
        return run_script()
    if "admin" in sys.argv[1:]:
        return sys.exit(admin_command(sys.argv[sys.argv.index("admin") + 1:]))
    managed = "--managed" in sys.argv
    if managed:
        LOG.parent.mkdir(parents=True, exist_ok=True)
        old = LOG.with_suffix(".old.log")
        try:
            if time.time() - old.stat().st_mtime > KEEP_OLD:
                old.unlink()
        except OSError:
            pass
        log = open(LOG, "a", encoding="utf-8", errors="backslashreplace", buffering=1)
        faulthandler.enable(log)
        sys.stdout = sys.stderr = Stamped(log, old)
        if os.environ.get("DASHHUB_LAST_EXIT"):
            print(f"The previous server stopped: {os.environ.pop('DASHHUB_LAST_EXIT')}.")
    from .web import serve

    if serve(managed) == "failed":
        sys.exit(1)


if __name__ == "__main__":
    main()
