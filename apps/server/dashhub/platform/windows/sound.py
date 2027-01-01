import atexit
import contextlib
import ctypes as c
import functools
import struct
import threading
import time
import uuid
from ctypes import wintypes as w

P = c.c_void_p
OUTPUT, INPUT, EITHER = 0, 1, 2
CONSOLE, MULTIMEDIA = 0, 1
INPROC, ALL = 1, 7
TEXT = 31
NO_INTERFACE, NOT_FOUND = -2147467262, -2147023728
CHECK_EVERY = 60

ole32 = c.OleDLL("ole32")
_free = c.WinDLL("ole32").CoTaskMemFree
_free.argtypes, _free.restype = [P], None


class Key(c.Structure):
    _fields_ = [("set", c.c_byte * 16), ("number", w.DWORD)]


class Variant(c.Structure):
    _fields_ = [("kind", w.USHORT), ("reserved", w.USHORT * 3), ("text", P), ("rest", P)]


def guid(name):
    return (c.c_byte * 16).from_buffer_copy(uuid.UUID(name).bytes_le)


def method(slot, *types):
    return c.WINFUNCTYPE(c.HRESULT, *types)(slot, "")


UNKNOWN, NOTICES = guid("00000000-0000-0000-C000-000000000046"), guid("7991EEC9-7E89-4D85-8390-6C703CEC60C0")
ENUMERATOR, DEVICES = guid("BCDE0395-E52F-467C-8E3D-C4579291692E"), guid("A95664D2-9614-4F35-A746-DE8DB63617E6")
POLICY, DEFAULTS = guid("870AF99C-171D-4F9E-AF0D-E63DF40C2BC9"), guid("F8679F50-850A-41CF-9C72-430F290290C8")
VOLUME, APP_VOLUME = guid("5CDF2C82-841E-4546-9722-0CF74078229A"), guid("87CE5498-68D6-44E5-9215-6DA47EF883D8")
SESSIONS, SESSION = guid("77AA99A0-1BD6-484F-8BC7-2C654C9A9B6F"), guid("BFB7FF88-7239-4FC9-8FA2-07C950BE9C6D")
NAME, DESCRIPTION = (Key(guid("A45C254E-DF1C-4EFD-8020-67D146A850E0"), n) for n in (14, 2))
CLIENT, OPENED, AGILE = guid("1CB9AD4C-DBFA-4C32-B178-C2F568A703B2"), guid("41D949AB-9862-444A-80F6-C261334DA5EB"), guid("94EA2B94-E9CC-49E0-C0FF-EE64CA8F5B90")
HARDWARE = Key(guid("B3F8FA53-0004-438E-9003-51A46E139BFC"), 2)

_query, _release = method(0, P, P), c.WINFUNCTYPE(c.c_ulong)(2, "")
_list, _default, _listen, _leave = method(3, w.DWORD, w.DWORD, P), method(4, w.DWORD, w.DWORD, P), method(6, P), method(7, P)
_named = method(5, w.LPCWSTR, P)
_count, _item = method(3, P), method(4, w.UINT, P)
activate, _store, _device_id, _property = method(3, P, w.DWORD, P, P), method(4, w.DWORD, P), method(5, P), method(5, P, P)
_set_level, _level, _set_mute, _mute = method(7, c.c_float, P), method(9, P), method(14, w.BOOL, P), method(15, P)
_sessions, _state, _program = method(5, P), method(3, P), method(14, P)
_set_app_level, _app_level, _set_app_mute, _app_mute = method(3, c.c_float, P), method(4, P), method(5, w.BOOL, P), method(6, P)
_set_default = method(13, w.LPCWSTR, w.DWORD)


class Ref(P):
    def __del__(self, release=_release):
        if self.value:
            release(self)


def ask(call, *args):
    out = Ref()
    call(*args, c.byref(out))
    return out


def value(kind, read, item):
    out = kind()
    read(item, c.byref(out))
    return out.value


def device_id(device):
    at = value(P, _device_id, device)
    try:
        return c.wstring_at(at)
    finally:
        _free(at)


def _text(store, key):
    found = Variant()
    _property(store, c.byref(key), c.byref(found))
    try:
        return c.wstring_at(found.text) if found.kind == TEXT and found.text else None
    finally:
        ole32.PropVariantClear(c.byref(found))


class Device:
    def __init__(self, item):
        self.item, self.at = item, time.monotonic()

    @functools.cached_property
    def id(self):
        return device_id(self.item)

    @functools.cached_property
    def volume(self):
        return ask(activate, self.item, VOLUME, ALL, None)


class Sound:
    # Windows takes 4 ms to name its default device and 3 more to open it, so both are kept until it says that a device changed.
    def __init__(self):
        self.lock, self.changed, self.devices, self.found = threading.RLock(), False, None, {}
        # Keeps COM up for the whole program: what is kept works on any thread and outlives the one that asked for it.
        ole32.CoIncrementMTAUsage(c.byref(P()))
        call = c.WINFUNCTYPE
        self.calls = (call(c.c_long, P, P, P)(self._is), call(c.c_ulong, P)(lambda *_: 1), call(c.c_ulong, P)(lambda *_: 1),
                      *(call(c.c_long, P, *types)(self._change) for types in ((P, w.DWORD), (P,), (P,), (w.DWORD, w.DWORD, P), (P, Key))))
        self.table = (P * len(self.calls))(*(c.cast(f, P) for f in self.calls))
        self.listener = P(c.addressof(self.table))

    @staticmethod
    def _is(this, kind, out):
        known = c.string_at(kind, 16) in (bytes(UNKNOWN), bytes(NOTICES))
        P.from_address(out).value = this if known else None
        return 0 if known else NO_INTERFACE

    def _change(self, *_):
        self.changed = True
        return 0

    def enumerator(self):
        if self.devices is None:
            devices = ask(ole32.CoCreateInstance, ENUMERATOR, None, INPROC, DEVICES)
            _listen(devices, c.byref(self.listener))
            self.devices = devices
        return self.devices

    def forget(self):
        with self.lock:
            devices, self.devices = self.devices, None
            self.found.clear()
            if devices:
                with contextlib.suppress(OSError):
                    _leave(devices, c.byref(self.listener))

    def default(self, flow, within=CHECK_EVERY):
        with self.lock:
            if self.changed:
                self.changed = False
                self.found.clear()
            device = self.found.get(flow)
            kept = device is not None and time.monotonic() - device.at < within
            if not kept:
                try:
                    self.found[flow] = device = Device(ask(_default, self.enumerator(), flow, MULTIMEDIA))
                except OSError as e:
                    if e.winerror != NOT_FOUND:
                        self.forget()
                    raise
            return device, kept

    def use(self, job, flow=OUTPUT, within=CHECK_EVERY):
        device, kept = self.default(flow, within)
        try:
            return job(device)
        except OSError:
            if not kept:
                raise
        self.forget()
        return job(self.default(flow)[0])


SOUND = Sound()
atexit.register(SOUND.forget)


def volume(level=None, mute=None, flow=OUTPUT):
    def job(device):
        if level is not None:
            _set_level(device.volume, min(1.0, max(0.0, float(level))), None)
        if mute is not None:
            _set_mute(device.volume, bool(mute), None)
        return round(value(c.c_float, _level, device.volume), 2), bool(value(w.BOOL, _mute, device.volume))

    # A change asks which device is the default one again: an action just before it may have switched it.
    return SOUND.use(job, flow, CHECK_EVERY if level is None and mute is None else 1)


class Session:
    def __init__(self, control):
        self.control, self.volume, self.pid = control, ask(_query, control, APP_VOLUME), value(w.DWORD, _program, control)

    def read(self):
        return value(c.c_float, _app_level, self.volume), bool(value(w.BOOL, _app_mute, self.volume)), value(c.c_int, _state, self.control) == 1

    def set(self, level=None, mute=None):
        if level is not None:
            _set_app_level(self.volume, level, None)
        if mute is not None:
            _set_app_mute(self.volume, bool(mute), None)


def sessions(within=CHECK_EVERY):
    def job(device):
        # A manager that is kept leaves out the programs that started since.
        found = ask(_sessions, ask(activate, device.item, SESSIONS, ALL, None))
        return [Session(ask(_query, ask(_item, found, i), SESSION)) for i in range(value(c.c_int, _count, found))]

    return SOUND.use(job, within=within)


def devices(flow):
    with SOUND.lock:
        found, out = ask(_list, SOUND.enumerator(), flow, 1), []
    for i in range(value(w.UINT, _count, found)):
        device = ask(_item, found, i)
        store = ask(_store, device, 0)
        out.append((device_id(device), _text(store, NAME) or _text(store, DESCRIPTION), _text(store, HARDWARE)))
    return out


def defaults():
    out = []
    for flow in (OUTPUT, INPUT):
        try:
            out.append(SOUND.default(flow)[0].id)
        except OSError:
            out.append(None)
    return out


class Opener:
    """What Windows calls back once the sound of one app is open. It outlives each call: Windows may still hold it after an answer that came too late."""

    def __init__(self):
        self.lock, self.opened = threading.Lock(), threading.Event()
        call = c.WINFUNCTYPE
        self.calls = (call(c.c_long, P, P, P)(self._is), call(c.c_ulong, P)(lambda *_: 1), call(c.c_ulong, P)(lambda *_: 1), call(c.c_long, P, P)(self._done))
        self.table = (P * len(self.calls))(*(c.cast(f, P) for f in self.calls))
        self.handler = P(c.addressof(self.table))

    @staticmethod
    def _is(this, kind, out):
        known = c.string_at(kind, 16) in (bytes(UNKNOWN), bytes(OPENED), bytes(AGILE))
        P.from_address(out).value = this if known else None
        return 0 if known else NO_INTERFACE

    def _done(self, *_):
        self.opened.set()
        return 0

    def open(self, pid, but=False):
        """The sound of a process and its children, or with `but` that of all the others."""
        # AUDIOCLIENT_ACTIVATION_PARAMS, in a PROPVARIANT that holds a blob.
        wanted = c.create_string_buffer(struct.pack("<III", 1, pid, but), 12)
        packed = c.create_string_buffer(struct.pack("<HxxxxxxIxxxxQ", 65, 12, c.addressof(wanted)), 24)
        with self.lock:
            self.opened.clear()
            self.given = wanted, packed
            asked = ask(c.OleDLL("mmdevapi").ActivateAudioInterfaceAsync, c.c_wchar_p("VAD\\Process_Loopback"), CLIENT, packed, c.byref(self.handler))
            if not self.opened.wait(5):
                raise TimeoutError("Windows did not open the sound of the app")
        result, client = c.c_long(), Ref()
        method(3, P, P)(asked, c.byref(result), c.byref(client))
        if result.value:
            raise c.WinError(result.value)
        return ask(_query, client, CLIENT)


OPENER = functools.cache(Opener)


def players():
    """The processes with a sound of their own, on every output: a mixer such as Sonar moves apps away from the default one."""
    import psutil

    out = {}
    with SOUND.lock:
        found = ask(_list, SOUND.enumerator(), OUTPUT, 1)
    for i in range(value(w.UINT, _count, found)):
        with contextlib.suppress(OSError):
            listed = ask(_sessions, ask(activate, ask(_item, found, i), SESSIONS, ALL, None))
            for n in range(value(c.c_int, _count, listed)):
                with contextlib.suppress(OSError, psutil.Error):
                    pid = value(w.DWORD, _program, ask(_query, ask(_item, listed, n), SESSION))
                    if pid and pid not in out:
                        process = psutil.Process(pid)
                        out[pid] = process, process.name().removesuffix(".exe")
    return [(process, name) for process, name in out.values() if process.is_running()]


def client_of(kind, name):
    """What records a source, and a function that tells when to open it again: the default device moved, or the app was closed."""
    import psutil

    SOUND.enumerator()
    if kind == "all":
        try:
            # The number of a process is a multiple of 4, so this leaves nothing out.
            return OPENER().open(1, but=True), lambda: False
        except (OSError, TimeoutError):
            kind, name = "output", "default"  # before Windows 10 2004
    if kind == "app":
        name = name.lower().removesuffix(".exe")
        process = next((process for process, program in players() if program.lower() == name), None)
        if process is None:
            raise LookupError(name)
        # The sound may come from a helper: the first process of the program has them all under it.
        with contextlib.suppress(psutil.Error):
            while (parent := process.parent()) and parent.name().lower().removesuffix(".exe") == name:
                process = parent
        return OPENER().open(process.pid), lambda: not process.is_running()
    flow = INPUT if kind == "input" else OUTPUT
    if name != "default":
        return ask(activate, ask(_named, SOUND.enumerator(), name), CLIENT, INPROC, None), lambda: False
    device = SOUND.default(flow, 0)[0]
    return ask(activate, device.item, CLIENT, INPROC, None), lambda: defaults()[flow] != device.id


def make_default(device):
    policy = ask(ole32.CoCreateInstance, POLICY, None, ALL, DEFAULTS)
    for role in (CONSOLE, MULTIMEDIA):
        _set_default(policy, device, role)
    SOUND.changed = True
