"""Native macOS input, with no elevated privileges or automatic TCC prompts."""
import os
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


def hotkey(combo, hold=0, during=None):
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
            if during:
                during()
            time.sleep(max(hold, 0.03))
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


def position():
    point = Q.CGEventGetLocation(Q.CGEventCreate(None))
    return point.x, point.y


def click(button="left", double=False):
    require_access()
    buttons = {"left":(Q.kCGMouseButtonLeft,Q.kCGEventLeftMouseDown,Q.kCGEventLeftMouseUp),
               "right":(Q.kCGMouseButtonRight,Q.kCGEventRightMouseDown,Q.kCGEventRightMouseUp),
               "middle":(Q.kCGMouseButtonCenter,Q.kCGEventOtherMouseDown,Q.kCGEventOtherMouseUp)}
    b, down, up = buttons[button]
    with LOCK:
        point = position()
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
            px, py = position()
            x, y = px + float(x), py + float(y)
        _post(Q.CGEventCreateMouseEvent(None, Q.kCGEventMouseMoved, (float(x), float(y)), Q.kCGMouseButtonLeft))


HELD = {"ctrl": Q.kCGEventFlagMaskControl, "shift": Q.kCGEventFlagMaskShift,
        "alt": Q.kCGEventFlagMaskAlternate, "cmd": Q.kCGEventFlagMaskCommand}
MOUSE_UP = (Q.kCGEventLeftMouseUp, Q.kCGEventRightMouseUp, Q.kCGEventOtherMouseUp)
WATCH_BUTTONS = {0: "left", 1: "right", 2: "middle", 3: "back", 4: "forward"}


def key_names(table=None):
    from .layout import mapping
    plain = {code: name for name, code in reversed(KEYS.items())}
    shifted = {}
    for char, (code, extra) in (mapping() if table is None else table).items():
        if not extra:
            plain[code] = char
        elif tuple(extra) == ("shift",):
            shifted[code] = char
    return plain, shifted


class Watch:
    # A listen-only event tap: macOS only calls it for key presses and clicks, never for pointer
    # movement, and never waits for it, so it cannot slow the keyboard or the mouse down.

    def __init__(self, emit, fail, mouse, exact=False):
        self.emit, self.fail, self.mouse, self.exact, self.mods = emit, fail, mouse, exact, frozenset()
        from .layout import ActiveMapping
        self.layout = ActiveMapping()
        self.layout_table = None
        self.plain, self.shifted, self.down = {}, {}, {}
        self.tap = self.loop = None
        self.ready = threading.Event()
        threading.Thread(target=self._run, daemon=True, name="input-watch").start()

    def stop(self):
        self.ready.wait(2)
        if self.loop is not None:
            Q.CFRunLoopStop(self.loop)

    def _event(self, proxy, kind, event, refcon):
        if kind in (Q.kCGEventTapDisabledByTimeout, Q.kCGEventTapDisabledByUserInput):
            Q.CGEventTapEnable(self.tap, True)
        elif Q.CGEventGetIntegerValueField(event, Q.kCGEventSourceUnixProcessID) != os.getpid():
            flags = Q.CGEventGetFlags(event)
            mods = frozenset(name for name, bit in HELD.items() if flags & bit)
            if kind == Q.kCGEventFlagsChanged:
                for name in self.mods ^ mods:
                    self.emit(frozenset(), name, name in mods)
                self.mods = mods
            elif kind == Q.kCGEventKeyUp:
                for name in self.down.pop(Q.CGEventGetIntegerValueField(event, Q.kCGKeyboardEventKeycode), ()):
                    self.emit(frozenset(), name, False)
            elif kind != Q.kCGEventKeyDown:
                number = Q.CGEventGetIntegerValueField(event, Q.kCGMouseEventButtonNumber)
                name = "mouse:" + WATCH_BUTTONS.get(number, f"button{number + 1}")
                if kind in MOUSE_UP:
                    self.emit(frozenset(), name, False)
                else:
                    self.emit(mods, name)
            elif not Q.CGEventGetIntegerValueField(event, Q.kCGKeyboardEventAutorepeat):
                table = self.layout.current()
                if table is not self.layout_table:
                    self.plain, self.shifted = key_names(table)
                    self.layout_table = table
                code = Q.CGEventGetIntegerValueField(event, Q.kCGKeyboardEventKeycode)
                plain, shifted = self.plain.get(code), self.shifted.get(code) if "shift" in mods else None
                # A trigger may name the key either way. A recording keeps one name per press.
                self.down[code] = ({plain or shifted} if self.exact else {plain, shifted}) - {None}
                for name in self.down[code]:
                    self.emit(mods, name)
        return event

    def _run(self):
        kinds = [Q.kCGEventKeyDown, Q.kCGEventKeyUp]
        # Only a recording wants the modifiers themselves.
        if self.exact:
            kinds.append(Q.kCGEventFlagsChanged)
        if self.mouse:
            kinds += [Q.kCGEventLeftMouseDown, Q.kCGEventRightMouseDown, Q.kCGEventOtherMouseDown, *MOUSE_UP]
        mask = sum(Q.CGEventMaskBit(kind) for kind in kinds)
        # Without Accessibility, creating the tap would make macOS show its own permission prompt.
        self.tap = AXIsProcessTrusted() and Q.CGEventTapCreate(Q.kCGSessionEventTap, Q.kCGHeadInsertEventTap,
                                                               Q.kCGEventTapOptionListenOnly, mask, self._event, None)
        if not self.tap:
            self.ready.set()
            return self.fail()
        self.loop = Q.CFRunLoopGetCurrent()
        Q.CFRunLoopAddSource(self.loop, Q.CFMachPortCreateRunLoopSource(None, self.tap, 0), Q.kCFRunLoopCommonModes)
        Q.CGEventTapEnable(self.tap, True)
        self.ready.set()
        Q.CFRunLoopRun()
        Q.CGEventTapEnable(self.tap, False)
        Q.CFMachPortInvalidate(self.tap)
