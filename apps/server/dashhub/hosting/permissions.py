"""What a DashHub server may ask a linked PC to do. The PC decides: it keeps these rights in its own data folder,
checks every request against them and reports a copy to the server, which can only show that copy."""

from ..dashboard.profiles import SENSITIVE, SENSITIVE_PLUGINS

# Every right a PC can give, in the order the editor lists them. "status" shares a few readings (CPU, the song playing),
# "extensions" lets the server's pages show this PC's extensions, "pages" lets the server's screens show this PC's own pages and
# use them like a screen of this PC: it is off unless the owner turns it on.
RIGHTS = ("control", "status", "extensions", "pages", "sleep", "advanced", "shutdown", "restart", "commands")
SENSITIVE_RIGHTS = ("sleep", "shutdown", "restart", "commands")
PRESETS = {
    "recommended": {"control": True, "status": True, "extensions": True, "pages": False, "sleep": True, "advanced": False, "shutdown": False, "restart": False, "commands": False},
    "none": dict.fromkeys(RIGHTS, False),
    "all": dict.fromkeys(RIGHTS, True),
}
DEFAULT = PRESETS["recommended"]

# Never run for a server, whatever the rights say: a free command line, emptying the bin, the PC's own logic and secrets.
NEVER = {"windows.command", "windows.recycle", "windows.power", "windows.sleep", "timers.set", "api.run", "api.refresh"}
NEVER_PLUGINS = {"flow", "agents", "activity", "push", "link", "api"}
# The few flow actions a server may use: a message on the PC itself.
ALLOWED_FLOW = {"flow.pc_notify", "flow.desktop_message"}
ADVANCED_PLUGINS = {"keyboard", "mouse", "bthid", "clipboard", *SENSITIVE_PLUGINS}
POWER = {"shutdown": "shutdown", "signout": "shutdown", "restart": "restart", "sleep": "sleep", "hibernate": "sleep"}
# What acts on the machine it runs on: on a page meant for another machine, these actions and controls go there.
MACHINE_PLUGINS = {"windows", "keyboard", "mouse", "brightness", "system", "link", "media", "notifications", "clipboard",
                   "battery", "discord", "voicemeeter", "sonar", "soundboard", "clips", "games", "steam", "radio", "midi"}
# The readings a PC shares with the right "status": nothing that names a window, a file or a person.
SHARED_STATE = {"system": None, "media": ("has", "playing", "title", "artist", "album", "app"),
                "windows": ("muted", "mic_muted", "volume", "mic_volume")}


def clean(rights):
    rights = rights if isinstance(rights, dict) else {}
    return {key: rights.get(key) is True for key in RIGHTS}


def preset_of(rights):
    rights = clean(rights)
    return next((name for name, values in PRESETS.items() if values == rights), "custom")


def right_for(do, params=None):
    """The right an action needs on the PC, or None when no server may ever run it."""
    do = str(do or "")
    plugin = do.partition(".")[0]
    if do == "link.power":
        return POWER.get(str((params or {}).get("what") or "shutdown"))
    if do == "link.cancel_power":
        return "control"
    if do == "link.control":
        control = str((params or {}).get("control") or "")
        return None if control.startswith("link.") else right_for(control)
    if do == "link.command":
        return "commands"
    if do in NEVER or (plugin in NEVER_PLUGINS and do not in ALLOWED_FLOW):
        return None
    # A notification's buttons would run their actions on this PC with no right checked.
    if do == "flow.pc_notify" and any(isinstance(b, dict) and b.get("actions") for b in (params or {}).get("buttons") or []):
        return None
    if do in SENSITIVE or plugin in ADVANCED_PLUGINS:
        return "advanced"
    return "control"


def page_right(do, params=None):
    """The right a button of this PC's own pages needs when a screen of the server presses it. The owner wrote the button, so
    the PC's own logic runs, but what a right guards stays guarded: power, a command line, typing as the owner, the home."""
    do = str(do or "")
    if do == "windows.power":
        return POWER.get(str((params or {}).get("what") or "shutdown"), "shutdown")
    if do == "windows.sleep":
        return "sleep"
    if do == "windows.command":
        return "commands"
    return "advanced" if do in SENSITIVE or do.partition(".")[0] in ADVANCED_PLUGINS else "control"


def allowed(rights, do, params=None):
    right = right_for(do, params)
    return right is not None and clean(rights).get(right, False)


def client_effects(items):
    """What a remote screen may be told to do after an action: show a message or open a page."""
    return [c for c in items or [] if isinstance(c, dict) and c.get("type") in ("toast", "open")]


def shared_state(state):
    out = {}
    for key, fields in SHARED_STATE.items():
        value = state.get(key)
        if not isinstance(value, dict):
            continue
        out[key] = dict(value) if fields is None else {k: value[k] for k in fields if k in value}
    return out


# What the server lets each linked PC do, set in the server's editor. These are the server's to give, the way the
# rights above are the PC's: a PC can never grant itself one of them.
GRANTS = ("show", "edit", "control", "see_devices", "manage_devices", "manage_pcs")
GRANTS_DEFAULT = {"show": True, "edit": True, "control": True, "see_devices": True, "manage_devices": False, "manage_pcs": False}


def clean_grants(grants):
    grants = grants if isinstance(grants, dict) else {}
    return {key: grants[key] is True if key in grants else GRANTS_DEFAULT[key] for key in GRANTS}
