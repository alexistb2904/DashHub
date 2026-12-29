"""Starting programs with a clean environment, on every system, and reading the desktop files and icons of Linux."""
import asyncio
import glob
import locale
import os
import re
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

HOME = Path.home()
FIELD_CODES = re.compile(r"%[fFuUdDnNickvm]")
ALIASES = {"spotify-launcher": "spotify", "steam-runtime": "steam"}
WRAPPERS = {"env", "sh", "bash", "exec", "nohup", "setsid", "gamemoderun", "prime-run", "mangohud"}


def die_with_parent():
    """For a helper that runs as long as DashHub: it ends with it, even when DashHub is killed. A `pactl subscribe` left
    behind keeps a PulseAudio connection, and past about 64 PipeWire refuses every new client of the session."""
    import ctypes
    import signal

    ctypes.CDLL(None, use_errno=True).prctl(1, signal.SIGTERM)  # PR_SET_PDEATHSIG


def clean_env():
    env = dict(os.environ)
    for key in ("LD_LIBRARY_PATH", "LD_PRELOAD"):
        original = env.pop(key + "_ORIG", None)
        if original is not None:
            env[key] = original
        elif key in env and getattr(sys, "frozen", False):
            del env[key]
        # The AppImage launcher sets its own libraries before PyInstaller does, so the restored value still points at them.
        if key in env and (appdir := env.get("APPDIR")):
            env[key] = os.pathsep.join(p for p in env[key].split(os.pathsep) if p and not p.startswith(appdir))
            if not env[key]:
                del env[key]
    for key in ("PYTHONHOME", "PYTHONPATH", "_MEIPASS2", "_PYI_APPLICATION_HOME_DIR", "_PYI_ARCHIVE_FILE", "_PYI_PARENT_PROCESS_LEVEL"):
        env.pop(key, None)
    if sys.platform == "darwin":
        # Finder/LaunchAgent launches do not inherit an interactive shell PATH.
        paths = env.get("PATH", "").split(os.pathsep)
        for path in ("/opt/homebrew/bin", "/usr/local/bin", str(HOME / ".local" / "bin"), "/usr/bin", "/bin", "/usr/sbin", "/sbin"):
            if path not in paths:
                paths.append(path)
        env["PATH"] = os.pathsep.join(p for p in paths if p)
    return env


def which(*names):
    for name in names:
        found = shutil.which(name, path=clean_env().get("PATH")) if sys.platform == "darwin" else shutil.which(name)
        if found:
            return found
    return None


def spawn(args, shell=False, cwd=None):
    return subprocess.Popen(args, shell=shell, cwd=cwd, env=clean_env(), stdin=subprocess.DEVNULL,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)


def open_url(url):
    if sys.platform == "win32":
        os.startfile(url)
    else:
        spawn(["open" if sys.platform == "darwin" else "xdg-open", url])


def run(args, timeout=5):
    out = subprocess.run(args, env=clean_env(), stdin=subprocess.DEVNULL, capture_output=True, text=True, errors="replace", timeout=timeout)
    if out.returncode:
        raise RuntimeError((out.stderr or out.stdout).strip() or f"{args[0]}: exit {out.returncode}")
    return out.stdout


async def arun(*args, timeout=5):
    proc = await asyncio.create_subprocess_exec(*args, env=clean_env(), stdin=subprocess.DEVNULL,
                                                stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        out, err = await asyncio.wait_for(proc.communicate(), timeout)
    except asyncio.TimeoutError:
        proc.kill()
        await proc.wait()
        raise RuntimeError(f"{args[0]}: timeout")
    if proc.returncode:
        raise RuntimeError(err.decode(errors="replace").strip() or f"{args[0]}: exit {proc.returncode}")
    return out.decode(errors="replace")


def data_dirs():
    dirs = [os.environ.get("XDG_DATA_HOME") or str(HOME / ".local" / "share")]
    dirs += (os.environ.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share").split(":")
    dirs += [str(HOME / ".local/share/flatpak/exports/share"), "/var/lib/flatpak/exports/share", "/var/lib/snapd/desktop"]
    return list(dict.fromkeys(d.rstrip("/") for d in dirs if d))


def _lang_keys(key):
    lang = (os.environ.get("LC_MESSAGES") or os.environ.get("LANG") or locale.getlocale()[0] or "").split(".")[0]
    keys = [f"{key}[{lang}]", f"{key}[{lang.split('_')[0]}]"] if lang else []
    return keys + [key]


def read_entry(path):
    import configparser

    parser = configparser.RawConfigParser(interpolation=None, strict=False)
    parser.optionxform = str
    try:
        parser.read(path, encoding="utf-8")
        entry = dict(parser["Desktop Entry"])
    except (configparser.Error, KeyError, OSError, UnicodeDecodeError):
        return None
    entry["_name"] = next((entry[k] for k in _lang_keys("Name") if entry.get(k)), "")
    return entry


def exec_args(entry, extra=()):
    command = FIELD_CODES.sub("", entry.get("Exec", "")).replace("%%", "%")
    try:
        args = shlex.split(command)
    except ValueError:
        args = command.split()
    return args + list(extra)


def flatpak_id(entry):
    args = exec_args(entry)
    if args and os.path.basename(args[0]) == "flatpak" and "run" in args:
        return entry.get("X-Flatpak") or next((a for a in reversed(args) if not a.startswith("-") and "." in a), None)
    return entry.get("X-Flatpak")


def _command(entry):
    args = exec_args(entry)
    while args and (os.path.basename(args[0]) in WRAPPERS or "=" in args[0] or args[0].startswith("-")):
        args = args[1:]
    return args[0] if args else ""


def runnable(entry):
    target = _command(entry)
    return bool(flatpak_id(entry) or (target and (shutil.which(target) or os.path.isfile(target))))


def process_from_entry(entry):
    flat = flatpak_id(entry)
    if flat:
        return flat
    target = _command(entry)
    name = os.path.basename(shutil.which(target) or target) if target else ""
    return ALIASES.get(name, name)


def desktop_files():
    seen, out = set(), []
    for base in data_dirs():
        root = os.path.join(base, "applications")
        for path in sorted(glob.glob(os.path.join(root, "**", "*.desktop"), recursive=True)):
            desktop_id = os.path.relpath(path, root).replace(os.sep, "-")
            if desktop_id not in seen:
                seen.add(desktop_id)
                out.append(path)
    return out


def find_desktop(*ids):
    files = {os.path.basename(p).lower(): p for p in desktop_files()}
    for wanted in ids:
        if wanted.lower() in files:
            return files[wanted.lower()]
    return None


def applications():
    apps = {}
    for path in desktop_files():
        entry = read_entry(path)
        if not entry or entry.get("Type") != "Application" or entry.get("NoDisplay") == "true" or entry.get("Hidden") == "true":
            continue
        try_exec = entry.get("TryExec")
        if (try_exec and not shutil.which(try_exec)) or not runnable(entry):
            continue
        name = entry["_name"] or Path(path).stem
        if name.lower() in apps:
            continue
        apps[name.lower()] = {"name": name, "path": path, "process": process_from_entry(entry), "exe": path,
                              "icon": entry.get("Icon", ""), "flatpak": flatpak_id(entry) or ""}
    return sorted(apps.values(), key=lambda a: a["name"].lower())


def icon_theme():
    import configparser

    for file, section, key in ((HOME / ".config" / "kdeglobals", "Icons", "Theme"),
                               (HOME / ".config" / "gtk-3.0" / "settings.ini", "Settings", "gtk-icon-theme-name")):
        parser = configparser.RawConfigParser(strict=False)
        try:
            parser.read(file, encoding="utf-8")
            value = parser.get(section, key, fallback="")
        except (configparser.Error, OSError):
            value = ""
        if value:
            return value
    return ""


def _size_of(path):
    m = re.search(r"/(\d+)(?:x\d+)?(?:@\d+x?)?/", path)
    return int(m.group(1)) if m else (512 if "scalable" in path else 0)


def find_icon(name):
    if not name:
        return None
    if os.path.isabs(name):
        return name if os.path.isfile(name) else None
    themes = [t for t in (icon_theme(), "breeze", "breeze-dark", "Adwaita", "hicolor") if t]
    bases = [str(HOME / ".icons")] + [os.path.join(d, "icons") for d in data_dirs()]
    for theme in dict.fromkeys(themes):
        found = []
        for base in bases:
            root = os.path.join(base, theme)
            if os.path.isdir(root):
                found += glob.glob(os.path.join(root, "**", f"{glob.escape(name)}.png"), recursive=True)
                found += glob.glob(os.path.join(root, "**", f"{glob.escape(name)}.svg"), recursive=True)
        if found:
            png = sorted((p for p in found if p.endswith(".png")), key=lambda p: (_size_of(p) < 32, abs(_size_of(p) - 128)))
            return png[0] if png else found[0]
    for base in ("/usr/share/pixmaps", str(HOME / ".local/share/pixmaps")):
        for ext in ("png", "svg", "xpm"):
            path = os.path.join(base, f"{name}.{ext}")
            if os.path.isfile(path) and ext != "xpm":
                return path
    return None


def pick_file(title):
    zenity = which("zenity")
    kdialog = which("kdialog")
    desktop = os.environ.get("XDG_CURRENT_DESKTOP", "").upper()
    if kdialog and ("KDE" in desktop or not zenity):
        cmd = [kdialog, "--title", title, "--getopenfilename", str(HOME)]
    elif zenity:
        cmd = [zenity, "--file-selection", f"--title={title}", f"--filename={HOME}/"]
    else:
        return None
    try:
        out = subprocess.run(cmd, env=clean_env(), capture_output=True, text=True, errors="replace", timeout=600)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return out.stdout.strip() or None if out.returncode == 0 else None
