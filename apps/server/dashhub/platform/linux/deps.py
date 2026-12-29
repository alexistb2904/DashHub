import asyncio
import os
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

from ...core.paths import BUNDLE, FROZEN

RULES = BUNDLE / ("linux" if FROZEN else "deploy/linux") / "70-dashhub.rules"
RULES_TARGET = "/etc/udev/rules.d/70-dashhub.rules"
FAMILIES = {"debian": "debian", "ubuntu": "debian", "fedora": "fedora", "rhel": "fedora", "arch": "arch",
            "suse": "suse", "opensuse": "suse"}
INSTALL = {
    "debian": (["apt-get update -q || true", "DEBIAN_FRONTEND=noninteractive apt-get install -y {}"], "sudo apt install {}"),
    "fedora": (["dnf install -y {}"], "sudo dnf install {}"),
    "suse": (["zypper --non-interactive install {}"], "sudo zypper install {}"),
    "arch": (["pacman -S --needed --noconfirm {}"], "sudo pacman -S --needed {}"),
}
# id, binaries (any one is enough), packages for debian / fedora and suse / arch, when it matters
TOOLS = [
    ("audio", ["pactl"], ("pulseaudio-utils", "pulseaudio-utils", "libpulse"), "any"),
    ("clipboard", ["wl-copy"], ("wl-clipboard", "wl-clipboard", "wl-clipboard"), "wayland"),
    ("clipboard", ["xclip"], ("xclip", "xclip", "xclip"), "x11"),
    ("focus", ["xprop", "xdotool"], ("x11-utils", "xprop", "xorg-xprop"), "x11"),
    ("screen", ["xrandr", "kscreen-doctor"], ("x11-xserver-utils", "xrandr", "xorg-xrandr"), "x11"),
    ("links", ["xdg-open"], ("xdg-utils", "xdg-utils", "xdg-utils"), "any"),
    ("dialog", ["kdialog", "zenity"], ("kdialog", "kdialog", "kdialog"), "kde"),
    ("dialog", ["zenity", "kdialog"], ("zenity", "zenity", "zenity"), "other"),
    ("ping", ["ping"], ("iputils-ping", "iputils", "iputils"), "any"),
]


def os_release(text):
    out = {}
    for line in text.splitlines():
        key, sep, value = line.partition("=")
        if sep:
            out[key.strip()] = value.strip().strip("\"'")
    return out


def family(release):
    for name in [release.get("ID", ""), *release.get("ID_LIKE", "").split()]:
        if name in FAMILIES:
            return FAMILIES[name]
    return None


def applies(when, env):
    wayland = bool(env.get("WAYLAND_DISPLAY")) or env.get("XDG_SESSION_TYPE") == "wayland"
    kde = "KDE" in env.get("XDG_CURRENT_DESKTOP", "").upper()
    return {"any": True, "wayland": wayland, "x11": not wayland and bool(env.get("DISPLAY")), "kde": kde, "other": not kde}[when]


def rule_lines():
    try:
        return [line for line in RULES.read_text("utf-8").splitlines() if line.strip() and not line.startswith("#")]
    except OSError:
        return []


def check(release, env, which=shutil.which, uinput_ok=None):
    fam = family(release)
    index = {"debian": 0, "fedora": 1, "suse": 1, "arch": 2}.get(fam)
    missing = []
    for tid, bins, packages, when in TOOLS:
        if applies(when, env) and not any(which(b) for b in bins):
            missing.append({"id": tid, "tool": bins[0], "package": packages[index] if fam else None})
    if uinput_ok is None:
        uinput_ok = os.access("/dev/uinput", os.W_OK)
    rules = rule_lines()
    if not uinput_ok and rules:
        missing.append({"id": "uinput", "tool": "/dev/uinput", "package": None})
    packages = sorted({m["package"] for m in missing if m["package"]})
    root, shown = [], []
    if packages and fam:
        run, show = INSTALL[fam]
        root += [line.format(" ".join(packages)) for line in run]
        shown.append(show.format(" ".join(packages)))
    if any(m["id"] == "uinput" for m in missing):
        lines = " ".join(shlex.quote(line) for line in rules)
        root += [f"printf '%s\\n' {lines} > {RULES_TARGET}", "udevadm control --reload-rules", "modprobe uinput || true", "udevadm trigger"]
        shown += [f"printf '%s\\n' {lines} | sudo tee {RULES_TARGET} > /dev/null",
                  "sudo udevadm control --reload-rules && sudo udevadm trigger"]
    return {
        "linux": True, "distro": release.get("PRETTY_NAME") or release.get("NAME") or "Linux", "family": fam,
        "missing": missing, "command": "\n".join(shown), "script": " && ".join(root),
        "can_install": bool(root) and which("pkexec") is not None,
    }


def status():
    try:
        release = os_release(Path("/etc/os-release").read_text("utf-8"))
    except OSError:
        release = {}
    return check(release, os.environ)


async def install():
    from ..xdg import clean_env

    script = status()["script"] if sys.platform.startswith("linux") else ""
    if not script:
        return {"ok": True}
    proc = await asyncio.create_subprocess_exec("pkexec", "/bin/sh", "-c", script, env=clean_env(),
                                                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    try:
        out, _ = await asyncio.wait_for(proc.communicate(), 900)
    except asyncio.TimeoutError:
        proc.kill()
        await proc.wait()
        return {"ok": False, "error": "timeout"}
    if proc.returncode in (126, 127):
        return {"ok": False, "error": "cancelled"}
    if proc.returncode:
        return {"ok": False, "error": out.decode("utf-8", "replace").strip()[-600:]}
    return {"ok": True}
