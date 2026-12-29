"""The folders of DashHub, settings.json, and the addresses this PC gives out."""
import ipaddress
import json
import os
import random
import socket
import sys
from pathlib import Path

FROZEN = getattr(sys, "frozen", False)
BUNDLE = Path(getattr(sys, "_MEIPASS", "")) if FROZEN else Path(__file__).resolve().parents[4]


APP_ID = "com.dashhub.desktop"


def _arg(name):
    if name in sys.argv[:-1]:
        return sys.argv[sys.argv.index(name) + 1]
    return None


def _data_dir():
    chosen = _arg("--data") or os.environ.get("DASHHUB_DATA")
    if chosen:
        return Path(chosen)
    if not FROZEN:
        return BUNDLE / "data"
    if sys.platform == "win32":
        return Path(os.environ.get("APPDATA", Path.home())) / APP_ID
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / APP_ID
    return Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share")) / APP_ID


def _server_mode():
    return "--server" in sys.argv or os.environ.get("DASHHUB_MODE", "").strip().lower() == "server"


# "Where to host": this computer (the default, nothing changes) or a DashHub server that runs without a screen.
SERVER = _server_mode()
SERVER_PORT = 8770
DATA = _data_dir()
PLUGINS = BUNDLE / "plugins"
USER_PLUGINS = DATA / "extensions"
# bundled extensions whose folder is not their id
FOLDERS = dict.fromkeys(("games", "steam", "epic", "gog", "xbox", "heroic", "lutris", "riot", "battlenet", "ea", "ubisoft", "amazon", "itch", "rockstar"),
                        "game_launcher")


def bundled(pid):
    return PLUGINS / FOLDERS.get(pid, pid)
WEB = BUNDLE / ("web/dist" if FROZEN else "apps/ui/dist")
ICONS = DATA / "icons"
SETTINGS = DATA / "settings.json"
LOG = DATA / "dashhub.log"

DEFAULTS = {"hub_ip": "", "pc_ip": "auto", "port": 0, "language": "auto", "time_format": "auto", "onboarded": False, "autostart": True, "disabled": [], "opted": [],
            "clients": [], "others": "none", "casts": [], "keyboard": "auto", "api_limits": {}, "seen_version": "",
            "interfaces": [], "display_failover": "", "old_tablets": False, "bluetooth": False, "hotspot": False, "apps": [], "desktop": {}}
KEYBOARDS = ("auto", "azerty", "qwerty", "qwertz")
PORTS = range(40000, 49000)


def read_json(path, default):
    try:
        return json.loads(path.read_text("utf-8"))
    except (OSError, ValueError):
        return default


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=1), "utf-8", "replace")
    tmp.replace(path)


def write_private(path, data):
    """Writes bytes in a file only its owner may read."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "wb") as out:
        out.write(data)
    tmp.replace(path)


def _env_port(name, fallback):
    try:
        port = int(os.environ.get(name, "") or _arg("--" + name.lower().removeprefix("dashhub_").replace("_", "-")) or fallback)
    except ValueError:
        return fallback
    return port if 0 < port < 65536 else fallback


def server_ports(settings):
    return settings["port"], _env_port("DASHHUB_TLS_PORT", settings["port"] + 1)


def raw_settings():
    stored = read_json(SETTINGS, None)
    settings = {**DEFAULTS, **(stored or {})}
    if SERVER:
        settings["onboarded"] = True
        settings["autostart"] = False
        settings["port"] = _env_port("DASHHUB_PORT", stored.get("port") if stored and stored.get("port") else SERVER_PORT)
    if stored is not None and "onboarded" not in stored:
        settings["onboarded"] = bool(stored.get("hub_ip"))
    if stored is not None and "casts" not in stored:
        settings["casts"] = [{"ip": settings["hub_ip"], "name": "", "show": ""}] if settings["hub_ip"] else []
    if not settings["port"]:
        settings["port"] = free_port()
    if stored != settings:
        write_json(SETTINGS, settings)
    return settings


def save_settings(patch):
    settings = {**raw_settings(), **patch}
    write_json(SETTINGS, settings)
    return settings


def load_settings():
    settings = raw_settings()
    settings["_pc_choice"] = settings["pc_ip"]
    if SERVER and os.environ.get("DASHHUB_ADDRESS", "").strip():
        settings["_pc_choice"] = os.environ["DASHHUB_ADDRESS"].strip()
    settings["_server"] = SERVER
    settings.update(locate(settings))
    return settings


def local_ip(toward):
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        for target in (toward, "192.168.0.1"):
            try:
                s.connect((target, 9))
                return s.getsockname()[0]
            except OSError:
                continue
    return "127.0.0.1"


def up_addresses():
    from ..platform.interfaces import adapters

    stats, every = adapters()
    out = {}
    for name, addrs in every.items():
        ips = [a.address for a in addrs if a.family == socket.AF_INET and not a.address.startswith(("127.", "169.254."))]
        if ips and (name not in stats or stats[name].isup):
            out[name] = ips
    return out


def locate(settings, up=None):
    """The addresses this PC gives out, from the choice in settings: a fixed address, some interfaces, or automatic.
    `pc_ip` is the preferred one, `_addresses` those a device may be given (empty: any of `_local`, the route decides)."""
    up = up_addresses() if up is None else up
    local = sorted({ip for ips in up.values() for ip in ips})
    fixed = [c.strip() for c in str(settings.get("_pc_choice", settings["pc_ip"])).split(",") if c.strip() not in ("", "auto")]
    route = local_ip(settings["hub_ip"] or "192.168.0.1")
    if fixed:
        chosen = list(dict.fromkeys(fixed))
    else:
        # A chosen interface that is down or has lost its address gives none: the others, or the route, take over.
        chosen = list(dict.fromkeys(ip for name in settings.get("interfaces") or () for ip in up.get(name, ())))
    primary = route if not chosen or route in chosen else chosen[0]
    return {"pc_ip": primary, "_addresses": chosen, "_local": local, "hub_url": f"http://{primary}:{settings['port']}/"}


def address_for(settings, peer):
    try:
        if ipaddress.ip_address(peer).version != 4:
            return settings["pc_ip"]
    except ValueError:
        return settings["pc_ip"]
    route = local_ip(peer)
    given, local = offered(settings), settings.get("_local") or ()
    if route in (settings.get("_addresses") or local) or route == hotspot_ip(settings):
        return route
    if set(given) & set(local):
        return settings["pc_ip"]
    # Behind Docker's bridge the addresses given are the host's and the route only shows the container's: the closest to the device wins.
    best = max(given, key=lambda ip: _shared_bits(ip, peer))
    return best if _shared_bits(best, peer) >= 8 else settings["pc_ip"]


def _shared_bits(a, b):
    try:
        diff = int(ipaddress.IPv4Address(a)) ^ int(ipaddress.IPv4Address(b))
    except ValueError:
        return -1
    return 32 - diff.bit_length()


def hub_url(settings, peer=""):
    return f"http://{address_for(settings, peer) if peer else settings['pc_ip']}:{settings['port']}/"


def hotspot_ip(settings):
    ip = settings.get("_hotspot")
    return ip if ip and ip in (settings.get("_local") or ()) else None


def offered(settings):
    hotspot = hotspot_ip(settings)
    return list(dict.fromkeys([settings["pc_ip"], *(settings.get("_addresses") or ()), *([hotspot] if hotspot else [])]))


def page_url(settings, *wanted):
    ip = next((w for w in wanted if w in offered(settings)), settings["pc_ip"])
    return f"http://{ip}:{settings['port']}/"


def port_free(port):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        try:
            s.bind(("0.0.0.0", int(port)))
            return True
        except (OSError, ValueError, OverflowError):
            return False


def free_port():
    for _ in range(200):
        port = random.choice(PORTS)
        if port_free(port):
            return port
    return 47615


def save_disabled(disabled, opted=()):
    save_settings({"disabled": sorted(disabled), "opted": sorted(opted)})
