import sys
from pathlib import Path


SERVER = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(SERVER))


from dashhub.platform.linux.deps import check, family, os_release  # noqa: E402

UBUNTU = os_release('NAME="Ubuntu"\nID=ubuntu\nID_LIKE=debian\nPRETTY_NAME="Ubuntu 24.04.1 LTS"\n')
MINT = os_release("ID=linuxmint\nID_LIKE='ubuntu debian'\n")
FEDORA = os_release("ID=fedora\nPRETTY_NAME=\"Fedora Linux 41\"\n")
MANJARO = os_release("ID=manjaro\nID_LIKE=arch\n")
VOID = os_release('ID="void"\n')
SUSE = os_release('ID=opensuse-tumbleweed\nID_LIKE="opensuse suse"\n')
assert [family(r) for r in (UBUNTU, MINT, FEDORA, MANJARO, SUSE)] == ["debian", "debian", "fedora", "arch", "suse"]

nothing = lambda name: None  # noqa: E731
everything = lambda name: "/usr/bin/" + name  # noqa: E731
GNOME_WAYLAND = {"WAYLAND_DISPLAY": "wayland-0", "XDG_CURRENT_DESKTOP": "GNOME"}
KDE_X11 = {"DISPLAY": ":0", "XDG_SESSION_TYPE": "x11", "XDG_CURRENT_DESKTOP": "KDE"}

r = check(UBUNTU, GNOME_WAYLAND, nothing, uinput_ok=False)
assert [m["id"] for m in r["missing"]] == ["audio", "clipboard", "links", "dialog", "ping", "uinput"], r["missing"]
assert r["command"].splitlines()[0] == "sudo apt install iputils-ping pulseaudio-utils wl-clipboard xdg-utils zenity"
assert "sudo tee /etc/udev/rules.d/70-dashhub.rules" in r["command"] and 'KERNEL=="uinput"' in r["command"]
assert r["script"].startswith("apt-get update -q || true && DEBIAN_FRONTEND=noninteractive apt-get install -y ")

r = check(MANJARO, KDE_X11, nothing, uinput_ok=True)
assert [m["id"] for m in r["missing"]] == ["audio", "clipboard", "focus", "screen", "links", "dialog", "ping"]
assert r["command"] == "sudo pacman -S --needed iputils kdialog libpulse xclip xdg-utils xorg-xprop xorg-xrandr"

r = check(FEDORA, KDE_X11, lambda n: n in ("xdotool", "kscreen-doctor", "zenity") and n, uinput_ok=True)
assert "focus" not in [m["id"] for m in r["missing"]] and "screen" not in [m["id"] for m in r["missing"]]
assert "dialog" not in [m["id"] for m in r["missing"]]

r = check(SUSE, GNOME_WAYLAND, nothing, uinput_ok=True)
assert r["command"] == "sudo zypper install iputils pulseaudio-utils wl-clipboard xdg-utils zenity"
assert r["script"] == "zypper --non-interactive install iputils pulseaudio-utils wl-clipboard xdg-utils zenity"

r = check(VOID, GNOME_WAYLAND, nothing, uinput_ok=True)
assert r["family"] is None and r["command"] == "" and not r["can_install"]
assert all(m["package"] is None for m in r["missing"]) and r["missing"][0]["tool"] == "pactl"

r = check(UBUNTU, GNOME_WAYLAND, everything, uinput_ok=True)
assert r["missing"] == [] and r["command"] == "" and r["script"] == "" and not r["can_install"]
assert check(UBUNTU, GNOME_WAYLAND, everything, uinput_ok=False)["can_install"]
print("ok")
