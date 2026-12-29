"""install.sh and a DashHub Server run by systemd: the update ends well or the old version is back, even without its terminal."""
import os
import pty
import select
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TMP = Path(tempfile.mkdtemp(prefix="dashhub-install-")).resolve()
BIN, STATE, CO, UNIT = TMP / "bin", TMP / "state", TMP / "co", TMP / "units/dashhub-server.service"
ENV = {"HOME": str(TMP / "home"), "TMPDIR": str(TMP), "PATH": f"{BIN}:/usr/bin:/bin", "TERM": "xterm"}
OLD, NEW = "server-v0.1.16", "server-v1.0.0"
STUBS = {
    # As the real one: no terminal, a session of its own, none of the variables of the caller.
    "systemd-run": f"""
        while case "$1" in -*) true ;; *) false ;; esac; do shift; done
        rm -f {STATE}/pid
        env -i HOME={TMP} "PATH={BIN}:/usr/bin:/bin" setsid sh -c 'echo $$ >{STATE}/pid; exec "$@"' sh "$@" </dev/null >/dev/null 2>&1 &
        until [ -s {STATE}/pid ]; do /usr/bin/sleep 0.05; done""",
    "systemctl": f"""
        pid=$(cat {STATE}/pid 2>/dev/null); folder=$(sed -n 's/^WorkingDirectory=//p' {UNIT})
        case "$*" in
          "show -p ActiveState dashhub-server-update.service") kill -0 "$pid" 2>/dev/null && echo ActiveState=active || echo ActiveState=inactive ;;
          "show -p MainPID dashhub-server-update.service") kill -0 "$pid" 2>/dev/null && echo "MainPID=$pid" || echo MainPID=0 ;;
          *ActiveState*) echo ActiveState=activating ;;
          *MainPID*) echo MainPID=42 ;;
          *WorkingDirectory*) echo "WorkingDirectory=$folder" ;;
          *FragmentPath*) echo FragmentPath={UNIT} ;;
          *ExecStart*) echo "ExecStart={{ path={CO}/.venv/bin/python ; argv[]=python -m dashhub }}" ;;
          is-active*) test -f "$folder/dashhub/__main__.py" ;;
          restart*) echo "$folder" >>{STATE}/restarts ;;
        esac""",
    "sudo": """
        while :; do case "$1" in -n|-H|-v) shift ;; -u) shift 2 ;; *) break ;; esac; done
        [ $# = 0 ] || exec "$@" """,
    "corepack": f"""
        [ "$2" = install ] && exec mkdir -p node_modules
        [ "$2" = build ] || exit 0
        touch {STATE}/building
        until [ -e {STATE}/build ]; do /usr/bin/sleep 0.05; done
        exit "$(cat {STATE}/build)" """,
    # A checkout stopped half way: files changed, HEAD not moved yet. Then a stop during the rollback: git dies, once.
    # Last, a disk that the update filled: git writes nothing until the files of the new version are gone.
    "git": f"""
        if [ -e {STATE}/half ] && [ "$5" = --detach ]; then
          cd {CO} && rm -r server/dashhub README && mkdir -p apps/server/dashhub && echo new >apps/server/dashhub/__main__.py
          touch {STATE}/halfway; exec /usr/bin/sleep 60
        fi
        case "$1" in checkout|reset) if rm {STATE}/stop 2>/dev/null; then kill -TERM 0; exit 128; fi ;; esac
        case "$1" in symbolic-ref|update-ref|reset) if [ -e {CO}/apps/ui/node_modules ] || [ -e {CO}/apps/server/dashhub/__main__.py ]; then
          echo "No space left on device" >&2; exit 128; fi ;; esac
        exec {shutil.which('git')} "$@" """,
    "sleep": "exit 0",
    **{name: "exit 1" for name in ("dpkg", "dpkg-query", "rpm", "pgrep", "pkill", "curl", "journalctl")},
}


def write(path, text="", mode=0o644):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, "utf-8")
    path.chmod(mode)


def git(*args, cwd=CO):
    identity = ("-c", "user.name=test", "-c", "user.email=test@localhost", "-c", "commit.gpgsign=false")
    return subprocess.run(["git", *identity, *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


def releases():
    origin = TMP / "origin"
    for file in ("server/dashhub/__main__.py", "server/requirements.txt", "README", "LICENSE"):
        write(origin / file, "old\n")
    write(origin / ".gitignore", ".venv\n")
    git("init", "-q", cwd=origin)
    git("add", ".", cwd=origin)
    git("commit", "-qm", "old", cwd=origin)
    git("tag", OLD, cwd=origin)
    shutil.rmtree(origin / "server")
    for file in ("server/dashhub/__main__.py", "apps/server/dashhub/__main__.py", "apps/server/requirements.txt", "apps/ui/package.json", "README"):
        write(origin / file, "new\n")
    write(origin / "tools/migrate.py", (ROOT / "tools/migrate.py").read_text("utf-8"))
    git("add", "-A", cwd=origin)
    git("commit", "-qm", "new", cwd=origin)
    git("tag", NEW, cwd=origin)


def server(build="0"):
    """A checkout of the old version with its unit, and a change of its owner in a file both versions share."""
    for folder in (CO, STATE):
        shutil.rmtree(folder, ignore_errors=True)
    STATE.mkdir()
    git("clone", "-q", str(TMP / "origin"), str(CO), cwd=TMP)
    git("checkout", "-q", OLD)
    write(CO / "LICENSE", "mine\n")
    write(CO / ".venv/bin/python", f'#!/bin/sh\n[ "$2" = pip ] || exec "{sys.executable}" "$@"\n', 0o755)
    write(UNIT, f"[Service]\nWorkingDirectory={CO}/server\nExecStart={CO}/.venv/bin/python -m dashhub\n")
    if build:
        write(STATE / "build", build)


class Terminal:
    def __init__(self):
        self.text = ""
        self.pid, self.screen = pty.fork()
        if self.pid == 0:
            os.umask(0o077)
            os.execvpe("bash", ["bash", str(ROOT / "install.sh")], ENV)

    def read(self, until=None):
        end = time.monotonic() + 60
        while until is None or until not in self.text:
            assert time.monotonic() < end, f"no {until!r} in:\n{self.text}"
            if select.select([self.screen], [], [], 1)[0]:
                try:
                    data = os.read(self.screen, 65536)
                except OSError:
                    data = b""
                if not data:
                    assert until is None, f"no {until!r} in:\n{self.text}"
                    break
                self.text += data.decode("utf-8", "replace")

    def type(self, text):
        os.write(self.screen, text.encode())

    def close(self):
        os.close(self.screen)
        return os.waitstatus_to_exitcode(os.waitpid(self.pid, 0)[1])


def wait(done, what):
    end = time.monotonic() + 60
    while not done():
        assert time.monotonic() < end, f"{what}\n{logs()}"
        time.sleep(0.05)


def logs():
    return "\n".join(f.read_text("utf-8") for f in TMP.glob("dashhub-server-update.*/*.log"))


def update_ended():
    try:
        os.kill(int((STATE / "pid").read_text()), 0)
    except ProcessLookupError:
        return True
    return False


def is_old():
    assert git("rev-parse", "HEAD") == git("rev-parse", OLD), logs()
    assert git("status", "--porcelain") == "M LICENSE", git("status", "--porcelain") + logs()
    assert f"WorkingDirectory={CO}/server\n" in UNIT.read_text(), logs()
    assert (CO / "server/dashhub/__main__.py").stat().st_mode & 0o777 == 0o644
    assert (STATE / "restarts").read_text().splitlines()[-1] == f"{CO}/server", logs()


def is_new():
    assert git("rev-parse", "HEAD") == git("rev-parse", NEW), logs()
    assert (CO / "LICENSE").read_text() == "mine\n"
    assert f"WorkingDirectory={CO}/apps/server\n" in UNIT.read_text(), logs()
    assert (STATE / "restarts").read_text().splitlines() == [f"{CO}/apps/server"], logs()


try:
    for name, script in STUBS.items():
        write(BIN / name, f"#!/bin/sh\n{script}\n", 0o755)
    (TMP / "home").mkdir()
    releases()

    server()
    terminal = Terminal()
    terminal.read("Do it now?")
    assert "Would restart the service" in terminal.text, terminal.text
    terminal.type("\n")
    terminal.read("desktop app on this computer too?")
    terminal.type("\n")
    terminal.read()
    assert terminal.close() == 0 and f"DashHub Server is at {NEW}" in terminal.text, terminal.text
    is_new()
    assert not list(TMP.glob("dashhub-*")), "temporary files left"

    server(build="3")
    terminal = Terminal()
    terminal.read("Do it now?")
    terminal.type("\n")
    terminal.read()
    assert terminal.close() == 1 and "Its previous version is back" in terminal.text, terminal.text
    is_old()

    server(build="3")
    git("checkout", "-qb", "mine")
    (STATE / "stop").touch()
    terminal = Terminal()
    terminal.read("Do it now?")
    terminal.type("\n")
    terminal.read()
    assert terminal.close() == 1 and "Its previous version is back" in terminal.text, terminal.text
    assert not (STATE / "stop").exists() and git("branch", "--show-current") == "mine"
    is_old()

    server()
    terminal = Terminal()
    terminal.read("Do it now?")
    terminal.type("\x04")
    terminal.read()
    assert terminal.close() == 0 and "Nothing was changed" in terminal.text and not (STATE / "pid").exists(), terminal.text

    for closed in (True, False):
        server(build=None)
        terminal = Terminal()
        terminal.read("Do it now?")
        terminal.type("\n")
        terminal.read("Building its pages")
        wait((STATE / "building").exists, "no build")
        assert {f.stat().st_mode & 0o777 for f in TMP.glob("dashhub-server-update.*/migrate.py")} == {0o644}
        if not closed:
            terminal.type("\x03\x03")
            terminal.read()
        terminal.close()
        assert not update_ended(), logs()
        again = subprocess.run(["bash", str(ROOT / "install.sh")], env=ENV, stdin=subprocess.DEVNULL, capture_output=True, text=True, start_new_session=True)
        assert again.returncode == 1 and "is being updated right now" in again.stderr, again.stdout + again.stderr
        write(STATE / "build", "3" if closed else "0")
        wait(update_ended, "the update does not end")
        is_old() if closed else is_new()

    server()
    (STATE / "half").touch()
    terminal = Terminal()
    terminal.read("Do it now?")
    terminal.type("\n")
    wait((STATE / "halfway").exists, "no checkout")
    os.killpg(int((STATE / "pid").read_text()), signal.SIGTERM)  # systemctl stop
    terminal.read()
    assert terminal.close() == 1 and "Its previous version is back" in terminal.text, terminal.text
    is_old()

    server()
    git("checkout", "-q", NEW)
    terminal = Terminal()
    terminal.read("desktop app on this computer too?")
    terminal.type("\n")
    terminal.read()
    terminal.close()
    assert "still names the old folder" in terminal.text and "Do it now?" not in terminal.text, terminal.text
finally:
    shutil.rmtree(TMP, ignore_errors=True)
print("test_install_server: ok")
