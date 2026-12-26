import ctypes
import struct
import threading
import time
from ctypes import wintypes

user32 = ctypes.windll.user32

VK = {
    "ctrl": 0x11, "shift": 0x10, "alt": 0x12, "win": 0x5B, "enter": 0x0D, "esc": 0x1B, "space": 0x20,
    "tab": 0x09, "backspace": 0x08, "delete": 0x2E, "insert": 0x2D, "home": 0x24, "end": 0x23,
    "pageup": 0x21, "pagedown": 0x22, "up": 0x26, "down": 0x28, "left": 0x25, "right": 0x27,
    "printscreen": 0x2C, "pause": 0x13, "capslock": 0x14,
    "volumeup": 0xAF, "volumedown": 0xAE, "volumemute": 0xAD,
    "medianext": 0xB0, "mediaprev": 0xB1, "mediaplay": 0xB3, "mediastop": 0xB2,
}
EXTENDED = {0x2E, 0x2D, 0x24, 0x23, 0x21, 0x22, 0x26, 0x28, 0x25, 0x27, 0x5B}
KEYEVENTF_EXTENDEDKEY, KEYEVENTF_KEYUP, KEYEVENTF_UNICODE = 1, 2, 4
MOUSE = {"left": (0x0002, 0x0004), "right": (0x0008, 0x0010), "middle": (0x0020, 0x0040)}
MOUSEEVENTF_MOVE, MOUSEEVENTF_WHEEL = 0x0001, 0x0800


def vk(key):
    key = key.strip().lower()
    if key in VK:
        return VK[key]
    if len(key) == 1 and key.isalnum():
        return ord(key.upper())
    if key.startswith("numpad") and key[6:].isdigit():
        return 0x60 + int(key[6:])
    if key.startswith("f") and key[1:].isdigit() and 1 <= int(key[1:]) <= 24:
        return 0x6F + int(key[1:])
    raise ValueError(f"unknown key: {key}")


def hotkey(combo, hold=0, during=None):
    codes = [vk(k) for k in combo.split("+") if k.strip()]

    def send(code, up=0):
        user32.keybd_event(code, user32.MapVirtualKeyW(code, 0), up | (KEYEVENTF_EXTENDEDKEY if code in EXTENDED else 0), 0)

    try:
        for code in codes:
            send(code)
        if during:
            during()
        time.sleep(max(hold, 0.05))
    finally:
        for code in reversed(codes):
            send(code, KEYEVENTF_KEYUP)
        time.sleep(0.05)


class _KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class _INPUT(ctypes.Structure):
    class _U(ctypes.Union):
        _fields_ = [("ki", _KEYBDINPUT), ("pad", ctypes.c_byte * 32)]

    _fields_ = [("type", wintypes.DWORD), ("u", _U)]


def type_text(text):
    units = text.encode("utf-16-le")
    events = []
    for i in range(0, len(units), 2):
        code = int.from_bytes(units[i:i + 2], "little")
        for flags in (KEYEVENTF_UNICODE, KEYEVENTF_UNICODE | KEYEVENTF_KEYUP):
            inp = _INPUT(type=1)
            inp.u.ki = _KEYBDINPUT(0, code, flags, 0, 0)
            events.append(inp)
    if events:
        user32.SendInput(len(events), (_INPUT * len(events))(*events), ctypes.sizeof(_INPUT))


def click(button="left", double=False):
    down, up = MOUSE[button]
    for _ in range(2 if double else 1):
        user32.mouse_event(down, 0, 0, 0, 0)
        user32.mouse_event(up, 0, 0, 0, 0)


def position():
    point = wintypes.POINT()
    return (point.x, point.y) if user32.GetCursorPos(ctypes.byref(point)) else None


def scroll(notches):
    user32.mouse_event(MOUSEEVENTF_WHEEL, 0, 0, int(notches) * 120, 0)


def move(x, y, relative=False):
    if relative:
        user32.mouse_event(MOUSEEVENTF_MOVE, int(x), int(y), 0, 0)
    else:
        user32.SetCursorPos(int(x), int(y))


_u32 = ctypes.WinDLL("user32", use_last_error=True)
_u32.CreateWindowExW.restype = wintypes.HWND
_u32.CreateWindowExW.argtypes = [wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD] + [ctypes.c_int] * 4 + [wintypes.HWND] * 2 + [ctypes.c_void_p] * 2
_u32.GetRawInputData.restype = wintypes.UINT
_u32.GetRawInputData.argtypes = [ctypes.c_void_p, wintypes.UINT, ctypes.c_void_p, ctypes.POINTER(wintypes.UINT), wintypes.UINT]
_u32.GetRawInputBuffer.restype = wintypes.UINT
_u32.GetRawInputBuffer.argtypes = [ctypes.c_void_p, ctypes.POINTER(wintypes.UINT), wintypes.UINT]
_u32.GetMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT]
_u32.DestroyWindow.argtypes = [wintypes.HWND]
_u32.GetForegroundWindow.restype = wintypes.HWND
_u32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.c_void_p]
_u32.GetWindowThreadProcessId.restype = wintypes.DWORD
_u32.GetKeyboardLayout.argtypes = [wintypes.DWORD]
_u32.GetKeyboardLayout.restype = ctypes.c_void_p
_u32.MapVirtualKeyExW.argtypes = [wintypes.UINT, wintypes.UINT, ctypes.c_void_p]
_u32.MapVirtualKeyExW.restype = wintypes.UINT
_k32 = ctypes.WinDLL("kernel32")

WM_INPUT, WM_QUIT, RID_INPUT, RIDEV_INPUTSINK, HWND_MESSAGE = 0x00FF, 0x0012, 0x10000003, 0x100, -3
HEADER = 8 + 2 * ctypes.sizeof(ctypes.c_void_p)
# shortcut: a 32-bit Python on 64-bit Windows gets a misaligned buffer from GetRawInputBuffer, so it reads one event at a time. Parse the WOW64 layout if a 32-bit build ever ships.
BATCHED, PILE_UP_MS = ctypes.sizeof(ctypes.c_void_p) == 8, 20
MOUSE_SIZE = HEADER + 24
ALL_MOUSE = bytes([MOUSE_SIZE]) * 512
BUTTONS = {0x0001: "left", 0x0004: "right", 0x0010: "middle", 0x0040: "back", 0x0100: "forward"}
RELEASES = {flag << 1: name for flag, name in BUTTONS.items()}
ANY_BUTTON = sum(BUTTONS) + sum(RELEASES)
NONE = frozenset()
HELD = {"ctrl": (0x11,), "shift": (0x10,), "alt": (0x12,), "win": (0x5B, 0x5C)}
MODIFIER_NAMES = {code: name for name, codes in HELD.items() for code in codes}
NAMES = {code: name for name, code in VK.items()}
_head, _mouse, _keyboard = struct.Struct("II"), struct.Struct("H"), struct.Struct("4H")


class _Device(ctypes.Structure):
    _fields_ = [("page", wintypes.USHORT), ("usage", wintypes.USHORT), ("flags", wintypes.DWORD), ("hwnd", wintypes.HWND)]


def foreground_layout():
    window = _u32.GetForegroundWindow()
    thread = _u32.GetWindowThreadProcessId(window, None) if window else 0
    return _u32.GetKeyboardLayout(thread)


def key_name(code, scan=0, flags=0):
    # Keep special keys as Raw Input reports them (including Num Lock semantics).
    if code not in NAMES and not 0x60 <= code <= 0x87:
        layout = foreground_layout()
        if scan and layout and not flags & 6:  # no E0/E1 extended keys
            mapped = _u32.MapVirtualKeyExW(scan, 3, layout)  # MAPVK_VSC_TO_VK_EX
            if 0x30 <= mapped <= 0x39 or 0x41 <= mapped <= 0x5A or 0xBA <= mapped <= 0xE2:
                code = mapped
    else:
        layout = None
    if code in NAMES:
        return NAMES[code]
    if 0x30 <= code <= 0x39 or 0x41 <= code <= 0x5A:
        return chr(code).lower()
    if 0x60 <= code <= 0x69:
        return f"numpad{code - 0x60}"
    if 0x70 <= code <= 0x87:
        return f"f{code - 0x6F}"
    value = _u32.MapVirtualKeyExW(code, 2, layout) if layout else _u32.MapVirtualKeyW(code, 2)
    if value & 0x80000000:  # dead key
        return None
    char = chr(value & 0xFFFF).lower()
    return char if char.isprintable() and not char.isspace() else None


class Watch:
    # Raw Input on a message-only window: Windows queues a copy of each event for this thread,
    # so nothing here sits in the path of the keyboard or the mouse, unlike a low-level hook.
    # Injected events (no source device) are skipped, so DashHub's own keys and clicks never trigger anything.

    def __init__(self, emit, fail, mouse, injected=False, exact=False):
        self.emit, self.fail, self.mouse, self.injected, self.exact = emit, fail, mouse, injected, exact
        self.down, self.tid, self.ready, self.stopping = {}, 0, threading.Event(), False
        threading.Thread(target=self._run, daemon=True, name="input-watch").start()

    def stop(self):
        self.ready.wait(2)
        self.stopping = True
        _u32.PostThreadMessageW(self.tid, WM_QUIT, 0, 0)

    def _mods(self):
        return frozenset(name for name, codes in HELD.items() if any(_u32.GetAsyncKeyState(c) & 0x8000 for c in codes))

    def _event(self, buf, at=0):
        if buf[at] == b"\x00":
            flags = _mouse.unpack_from(buf, at + HEADER + 4)[0] & ANY_BUTTON
            if flags and (self.injected or any(buf[at + 8:at + HEADER // 2 + 4])):
                mods = self._mods()
                for bit, name in BUTTONS.items():
                    if flags & bit:
                        self.emit(mods, "mouse:" + name)
                for bit, name in RELEASES.items():
                    if flags & bit:
                        self.emit(NONE, "mouse:" + name, False)
            return
        scan, flags, _, code = _keyboard.unpack_from(buf, at + HEADER)
        if code >= 0xFF or not (self.injected or any(buf[at + 8:at + HEADER // 2 + 4])):
            return
        physical = (scan, flags & 6) if scan else (0, code)
        if flags & 1:
            if name := self.down.pop(physical, None):
                self.emit(NONE, name, False)
        elif physical not in self.down:
            # Only a recording wants the modifiers themselves.
            modifier = MODIFIER_NAMES.get(code)
            self.down[physical] = name = (modifier if self.exact else None) if modifier else key_name(code, scan, flags)
            if name:
                self.emit(self._mods(), name)

    def _drain(self, buf, size):
        read = False
        while True:
            size.value = len(buf)
            count = _u32.GetRawInputBuffer(buf, ctypes.byref(size), HEADER)
            if not 0 < count < 0xFFFFFFFF:
                return read
            read, end = True, count * MOUSE_SIZE
            # A mouse only moving is by far the usual batch: same-size entries, no button or wheel flag.
            # That is checked in three slices, without looking at the entries one by one.
            if buf[4:end:MOUSE_SIZE] != ALL_MOUSE[:count] or any(buf[HEADER + 4:end:MOUSE_SIZE]) or any(buf[HEADER + 5:end:MOUSE_SIZE]):
                at = 0
                for _ in range(count):
                    kind, length = _head.unpack_from(buf, at)
                    if kind or _mouse.unpack_from(buf, at + HEADER + 4)[0] & ANY_BUTTON:
                        self._event(buf, at)
                    at += (length + 7) & -8
            if end + MOUSE_SIZE <= len(buf):
                return read

    def _run(self):
        self.tid = _k32.GetCurrentThreadId()
        hwnd = _u32.CreateWindowExW(0, "STATIC", None, 0, 0, 0, 0, 0, HWND_MESSAGE, None, None, None)
        devices = [_Device(1, 6, RIDEV_INPUTSINK, hwnd)] + ([_Device(1, 2, RIDEV_INPUTSINK, hwnd)] if self.mouse else [])
        ok = hwnd and _u32.RegisterRawInputDevices((_Device * len(devices))(*devices), len(devices), ctypes.sizeof(_Device))
        msg, buf, size = wintypes.MSG(), ctypes.create_string_buffer(16384), wintypes.UINT()
        _u32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 0)
        self.ready.set()
        if not ok:
            return self.fail()
        while not self.stopping and _u32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            if msg.message != WM_INPUT:
                continue
            size.value = len(buf)
            if _u32.GetRawInputData(msg.lParam, RID_INPUT, buf, ctypes.byref(size), HEADER) <= len(buf):
                self._event(buf)
            # Waking for each mouse move costs about 40 microseconds a move. So while the mouse keeps moving,
            # this thread sleeps and reads what piled up in one call, and only waits on the queue again once it is still.
            while self.mouse and BATCHED and not self.exact and not self.stopping:
                _k32.Sleep(PILE_UP_MS)
                if not self._drain(buf, size):
                    break
        _u32.DestroyWindow(hwnd)
