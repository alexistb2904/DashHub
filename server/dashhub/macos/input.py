"""Native macOS input, with no elevated privileges or automatic TCC prompts."""
import threading
import time

import Quartz as Q
from ApplicationServices import AXIsProcessTrusted

LOCK = threading.RLock()
KEYS = dict(zip("asdfhgzxcvbqwerty", [0,1,2,3,4,5,6,7,8,9,11,12,13,14,15,17,16]))
KEYS.update({"t":17,"1":18,"2":19,"3":20,"4":21,"6":22,"5":23,"9":25,"7":26,"8":28,"0":29,
             "o":31,"u":32,"i":34,"p":35,"l":37,"j":38,"k":40,"n":45,"m":46,
             "enter":36,"return":36,"tab":48,"space":49,"backspace":51,"delete":117,"del":117,
             "esc":53,"escape":53,"home":115,"end":119,"pageup":116,"pagedown":121,
             "left":123,"right":124,"down":125,"up":126,"capslock":57,
             "f1":122,"f2":120,"f3":99,"f4":118,"f5":96,"f6":97,"f7":98,"f8":100,
             "f9":101,"f10":109,"f11":103,"f12":111,"f13":105,"f14":107,"f15":113,
             "f16":106,"f17":64,"f18":79,"f19":80,"f20":90})
KEYS.update({f"numpad{i}": code for i, code in enumerate([82,83,84,85,86,87,88,89,91,92])})
MODS = {"ctrl":(59,Q.kCGEventFlagMaskControl),"control":(59,Q.kCGEventFlagMaskControl),
        "shift":(56,Q.kCGEventFlagMaskShift),"alt":(58,Q.kCGEventFlagMaskAlternate),
        "option":(58,Q.kCGEventFlagMaskAlternate),"cmd":(55,Q.kCGEventFlagMaskCommand)}
for alias in ("win","super","meta","command"):
    MODS[alias] = MODS["cmd"]
# NX_KEYTYPE_PLAY/NEXT/PREVIOUS (IOKit hidsystem/ev_keymap.h). macOS routes these to the
# Now Playing app, like the keyboard's own media keys. There is no stop key.
MEDIA_KEYS = {"mediaplay": 16, "medianext": 17, "mediaprev": 18}
SYSTEM_DEFINED = 14  # NSEventTypeSystemDefined
AUX_CONTROL_BUTTONS = 8  # NX_SUBTYPE_AUX_CONTROL_BUTTONS


def require_access():
    if not AXIsProcessTrusted():
        raise PermissionError("macOS Accessibility permission is required in System Settings > Privacy & Security. Allow DashHub (or its server if listed).")


def _post(event):
    if event is None:
        raise RuntimeError("Unable to create macOS input event")
    Q.CGEventPost(Q.kCGHIDEventTap, event)


def _key(code, down, flags):
    event = Q.CGEventCreateKeyboardEvent(None, code, down)
    Q.CGEventSetFlags(event, flags)
    _post(event)


def hotkey(combo):
    keys = [k.strip().lower() for k in combo.split("+") if k.strip()]
    if not keys:
        return
    if keys in (["printscreen"], ["print"]):
        keys = ["cmd", "shift", "3"]
    if len(keys) == 1 and keys[0] in ("volumeup","volumedown","volumemute"):
        from .builtin import volume_key
        return volume_key(keys[0])
    if len(keys) == 1 and keys[0] in MEDIA_KEYS:
        return media_key(keys[0])
    require_access()
    from .layout import mapping
    with LOCK:
        layout = mapping() if any(len(key) == 1 for key in keys) else {}
        modifiers, ordinary = [], []
        for key in keys:
            if key in MODS:
                modifiers.append(MODS[key])
            elif len(key) == 1 and key in layout:
                code, extra = layout[key]
                modifiers.extend(MODS[name] for name in extra)
                ordinary.append((code, 0))
            elif key in KEYS and (len(key) != 1 or not layout):
                ordinary.append((KEYS[key], 0))
            else:
                raise ValueError(f"Unsupported key in the active macOS keyboard layout: {key}")
        resolved = list(dict.fromkeys(modifiers)) + ordinary
        flags, pressed = 0, []
        try:
            for code, flag in resolved:
                flags |= flag
                _key(code, True, flags)
                pressed.append((code, flag))
            time.sleep(0.03)
        finally:
            for code, flag in reversed(pressed):
                flags &= ~flag
                _key(code, False, flags)


def _media_event(code, down):
    from AppKit import NSEvent
    state = 0xA if down else 0xB
    return NSEvent.otherEventWithType_location_modifierFlags_timestamp_windowNumber_context_subtype_data1_data2_(
        SYSTEM_DEFINED, (0, 0), state << 8, 0, 0, None, AUX_CONTROL_BUTTONS, (code << 16) | (state << 8), -1)


def media_key(name):
    """Press and release a system media key (play/pause, next, previous) for whatever app owns Now Playing.

    With no Now Playing app, macOS may open Apple Music on play, exactly as the keyboard key does.
    """
    code = MEDIA_KEYS[name]
    require_access()
    import objc
    with LOCK, objc.autorelease_pool():
        for down in (True, False):
            event = _media_event(code, down)
            _post(event.CGEvent() if event is not None else None)


def type_text(text):
    require_access()
    with LOCK:
        for char in text:
            encoded = char.encode("utf-16-le")
            units = [chr(int.from_bytes(encoded[i:i+2], "little")) for i in range(0, len(encoded), 2)]
            for down in (True, False):
                event = Q.CGEventCreateKeyboardEvent(None, 0, down)
                Q.CGEventKeyboardSetUnicodeString(event, len(units), units)
                _post(event)


def _position():
    point = Q.CGEventGetLocation(Q.CGEventCreate(None))
    return point.x, point.y


def click(button="left", double=False):
    require_access()
    buttons = {"left":(Q.kCGMouseButtonLeft,Q.kCGEventLeftMouseDown,Q.kCGEventLeftMouseUp),
               "right":(Q.kCGMouseButtonRight,Q.kCGEventRightMouseDown,Q.kCGEventRightMouseUp),
               "middle":(Q.kCGMouseButtonCenter,Q.kCGEventOtherMouseDown,Q.kCGEventOtherMouseUp)}
    b, down, up = buttons[button]
    with LOCK:
        point = _position()
        for count in range(1, 3 if double else 2):
            for kind in (down, up):
                event = Q.CGEventCreateMouseEvent(None, kind, point, b)
                Q.CGEventSetIntegerValueField(event, Q.kCGMouseEventClickState, count)
                _post(event)
            if double:
                time.sleep(0.05)


def scroll(notches):
    require_access()
    with LOCK:
        _post(Q.CGEventCreateScrollWheelEvent(None, Q.kCGScrollEventUnitLine, 1, int(notches)))


def move(x, y, relative=False):
    require_access()
    with LOCK:
        if relative:
            px, py = _position()
            x, y = px + float(x), py + float(y)
        _post(Q.CGEventCreateMouseEvent(None, Q.kCGEventMouseMoved, (float(x), float(y)), Q.kCGMouseButtonLeft))
