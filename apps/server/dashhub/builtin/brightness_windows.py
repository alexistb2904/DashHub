import ctypes
import hashlib
from ctypes import wintypes as w
from functools import lru_cache
from uuid import UUID

import pythoncom
from pywintypes import com_error

from ..platform.windows import wmi
from .brightness import percentage


CONSOLE_DISPLAY_STATE = UUID("6fe69556-704a-47a0-8f24-c28d936fda47").bytes_le
DEVICE_NOTIFY_CALLBACK = 2
_display = {"state": 1}


class PowerSetting(ctypes.Structure):
    _fields_ = [("setting", ctypes.c_ubyte * 16), ("length", w.DWORD), ("data", w.DWORD)]


PowerCallback = ctypes.WINFUNCTYPE(w.ULONG, w.LPVOID, w.ULONG, ctypes.POINTER(PowerSetting))


class PowerSubscription(ctypes.Structure):
    _fields_ = [("callback", PowerCallback), ("context", w.LPVOID)]


@PowerCallback
def _display_changed(_context, _kind, setting):
    if setting:
        _display["state"] = setting.contents.data
    return 0


@lru_cache(maxsize=1)
def _watch_display():
    # Windows calls back with the current state at once, then on each change. The cached result keeps the subscription alive.
    subscription, handle = PowerSubscription(_display_changed, None), w.HANDLE()
    register = ctypes.WinDLL("powrprof").PowerSettingRegisterNotification
    register.argtypes = [ctypes.c_char_p, w.DWORD, ctypes.POINTER(PowerSubscription), ctypes.POINTER(w.HANDLE)]
    register.restype = w.DWORD
    error = register(CONSOLE_DISPLAY_STATE, DEVICE_NOTIFY_CALLBACK, ctypes.byref(subscription), ctypes.byref(handle))
    if error:
        print(f"brightness: display state unavailable ({error})", flush=True)
    return subscription, handle


def display_off():
    _watch_display()
    return _display["state"] == 0


def _key(source, identifier):
    return source + "_" + hashlib.sha256(identifier.encode()).hexdigest()[:16]


def _read_panels(result, models, target, value, relative):
    for panel in wmi.rows(r"\\.\root\wmi:WmiMonitorBrightness"):
        if not wmi.get(panel, "Active"):
            continue
        instance = str(wmi.get(panel, "InstanceName"))
        parts = instance.split("\\")
        if len(parts) > 1:
            models.add(parts[1].upper())
        key = _key("wmi", instance)
        if target not in (None, "all", key):
            continue
        level = int(wmi.get(panel, "CurrentBrightness"))
        if target is not None:
            new = percentage(level + value if relative else value)
            try:
                from win32com.client import GetObject

                service = GetObject(r"winmgmts:\\.\root\wmi")
                new = min(wmi.get(panel, "Level"), key=lambda x: abs(new - x), default=new)
                methods = next(m for m in service.InstancesOf("WmiMonitorBrightnessMethods") if m.InstanceName == instance)
                params = methods.Methods_.Item("WmiSetBrightness").InParameters.SpawnInstance_()
                params.Properties_.Item("Timeout").Value = 0
                params.Properties_.Item("Brightness").Value = new
                outcome = methods.ExecMethod_("WmiSetBrightness", params)
                level = new if not outcome.ReturnValue else None
            except (com_error, StopIteration):
                level = None
        result[key] = ("core.brightness_internal", level, "core.brightness_unsupported")


def _panels(target, value, relative):
    result, models = {}, set()
    pythoncom.CoInitialize()
    try:
        _read_panels(result, models, target, value, relative)
    except com_error:
        pass
    finally:
        pythoncom.CoUninitialize()
    return result, models


class PhysicalMonitor(ctypes.Structure):
    _fields_ = [("handle", w.HANDLE), ("name", w.WCHAR * 128)]


class MonitorInfo(ctypes.Structure):
    _fields_ = [("size", w.DWORD), ("monitor", w.RECT), ("work", w.RECT), ("flags", w.DWORD), ("device", w.WCHAR * 32)]


class DisplayDevice(ctypes.Structure):
    _fields_ = [("size", w.DWORD), ("name", w.WCHAR * 32), ("label", w.WCHAR * 128), ("flags", w.DWORD),
                ("id", w.WCHAR * 128), ("key", w.WCHAR * 128)]


def windows_inputs(target=None, source=None):
    return windows_displays(target, source, input_mode=True)


def windows_displays(target=None, value=0, relative=False, input_mode=False):
    result, panels = _panels(None if input_mode else target, 0 if input_mode else value, relative)
    if input_mode:
        result = {}
    if target and target.startswith("wmi_"):
        return result
    call = ctypes.WINFUNCTYPE(w.BOOL, w.HMONITOR, w.HDC, ctypes.POINTER(w.RECT), w.LPARAM)
    user, ddc = ctypes.WinDLL("user32", use_last_error=True), ctypes.WinDLL("dxva2", use_last_error=True)
    user.EnumDisplayMonitors.argtypes = [w.HDC, ctypes.POINTER(w.RECT), call, w.LPARAM]
    user.GetMonitorInfoW.argtypes = [w.HMONITOR, ctypes.POINTER(MonitorInfo)]
    user.EnumDisplayDevicesW.argtypes = [w.LPCWSTR, w.DWORD, ctypes.POINTER(DisplayDevice), w.DWORD]
    ddc.GetNumberOfPhysicalMonitorsFromHMONITOR.argtypes = [w.HMONITOR, ctypes.POINTER(w.DWORD)]
    ddc.GetPhysicalMonitorsFromHMONITOR.argtypes = [w.HMONITOR, w.DWORD, ctypes.POINTER(PhysicalMonitor)]
    ddc.DestroyPhysicalMonitors.argtypes = [w.DWORD, ctypes.POINTER(PhysicalMonitor)]
    ddc.GetMonitorBrightness.argtypes = [w.HANDLE] + [ctypes.POINTER(w.DWORD)] * 3
    ddc.SetMonitorBrightness.argtypes = [w.HANDLE, w.DWORD]
    if input_mode:
        ddc.GetVCPFeatureAndVCPFeatureReply.argtypes = [w.HANDLE, w.BYTE, ctypes.POINTER(w.DWORD), ctypes.POINTER(w.DWORD), ctypes.POINTER(w.DWORD)]
        ddc.SetVCPFeature.argtypes = [w.HANDLE, w.BYTE, w.DWORD]
        ddc.GetCapabilitiesStringLength.argtypes = [w.HANDLE, ctypes.POINTER(w.DWORD)]
        ddc.CapabilitiesRequestAndCapabilitiesReply.argtypes = [w.HANDLE, ctypes.POINTER(ctypes.c_char), w.DWORD]
    reason = "core.brightness_ddc_unavailable"
    handles = []

    @call
    def collect(monitor, _dc, _rect, _data):
        handles.append(monitor)
        return True

    user.EnumDisplayMonitors(None, None, collect, 0)
    for monitor in handles:
        info, device = MonitorInfo(ctypes.sizeof(MonitorInfo)), DisplayDevice(ctypes.sizeof(DisplayDevice))
        if not user.GetMonitorInfoW(monitor, ctypes.byref(info)):
            continue
        user.EnumDisplayDevicesW(info.device, 0, ctypes.byref(device), 0)
        parts = device.id.split("\\")
        if len(parts) > 1 and parts[1].upper() in panels:
            continue
        identity = f"{info.device}/{device.id}" + (f"/{device.key}" if input_mode else "")
        count = w.DWORD()
        if input_mode and not device.id:
            continue
        if not ddc.GetNumberOfPhysicalMonitorsFromHMONITOR(monitor, ctypes.byref(count)) or not count.value:
            if input_mode:
                continue
            key = _key("ddc", f"{identity}/0")
            if target in (None, "all", key):
                result[key] = (device.label or info.device, None, reason)
            continue
        if input_mode and count.value != 1:
            continue
        physical = (PhysicalMonitor * count.value)()
        if not ddc.GetPhysicalMonitorsFromHMONITOR(monitor, count, physical):
            continue
        try:
            for n, screen in enumerate(physical):
                key = _key("ddc", f"{identity}/{n}")
                if target not in (None, "all", key):
                    continue
                display_name = info.device.rsplit("\\", 1)[-1]
                name = f"{screen.name or device.label or display_name} · {display_name}" if screen.name or device.label else display_name
                if input_mode:
                    from .monitor_inputs import parse_sources
                    current, maximum = w.DWORD(), w.DWORD()
                    if not ddc.GetVCPFeatureAndVCPFeatureReply(screen.handle, 0x60, None, ctypes.byref(current), ctypes.byref(maximum)) or not current.value:
                        continue
                    size, sources = w.DWORD(), []
                    if ddc.GetCapabilitiesStringLength(screen.handle, ctypes.byref(size)) and 1 < size.value <= 65536:
                        caps = ctypes.create_string_buffer(size.value)
                        if ddc.CapabilitiesRequestAndCapabilitiesReply(screen.handle, caps, size):
                            sources = parse_sources(caps.value.decode(errors="replace"))
                    if value is not None:
                        if sources and value not in set(sources) | {current.value}:
                            continue
                        if not ddc.SetVCPFeature(screen.handle, 0x60, value):
                            continue
                    result[key] = (name, current.value, sources)
                    continue
                low, current, high = w.DWORD(), w.DWORD(), w.DWORD()
                level = None
                if ddc.GetMonitorBrightness(screen.handle, ctypes.byref(low), ctypes.byref(current), ctypes.byref(high)) and high.value > low.value:
                    span = high.value - low.value
                    level = percentage((current.value - low.value) * 100 / span)
                    if target is not None:
                        new = percentage(level + value if relative else value)
                        raw = low.value + round(new * span / 100)
                        level = percentage((raw - low.value) * 100 / span) if ddc.SetMonitorBrightness(screen.handle, raw) else None
                result[key] = (name, level, reason)
        finally:
            ddc.DestroyPhysicalMonitors(count, physical)
    return result
