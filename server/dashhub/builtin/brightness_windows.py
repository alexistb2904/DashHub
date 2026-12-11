import ctypes
import hashlib
from ctypes import wintypes as w

import pythoncom
from pywintypes import com_error
from win32com.client import GetObject

from .brightness import percentage


def _key(source, identifier):
    return source + "_" + hashlib.sha256(identifier.encode()).hexdigest()[:16]


def _read_panels(result, models, target, value, relative):
    service = GetObject(r"winmgmts:\\.\root\wmi")
    for panel in service.ExecQuery("SELECT * FROM WmiMonitorBrightness WHERE Active = TRUE"):
        instance = str(panel.InstanceName)
        parts = instance.split("\\")
        if len(parts) > 1:
            models.add(parts[1].upper())
        key = _key("wmi", instance)
        if target not in (None, "all", key):
            continue
        level = int(panel.CurrentBrightness)
        if target is not None:
            new = percentage(level + value if relative else value)
            try:
                new = min(panel.Level, key=lambda x: abs(new - x), default=new)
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


def windows_displays(target=None, value=0, relative=False):
    result, panels = _panels(target, value, relative)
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
        identity = f"{info.device}/{device.id}"
        count = w.DWORD()
        if not ddc.GetNumberOfPhysicalMonitorsFromHMONITOR(monitor, ctypes.byref(count)) or not count.value:
            key = _key("ddc", f"{identity}/0")
            if target in (None, "all", key):
                result[key] = (device.label or info.device, None, reason)
            continue
        physical = (PhysicalMonitor * count.value)()
        if not ddc.GetPhysicalMonitorsFromHMONITOR(monitor, count, physical):
            continue
        try:
            for n, screen in enumerate(physical):
                key = _key("ddc", f"{identity}/{n}")
                if target not in (None, "all", key):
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
                display_name = info.device.rsplit("\\", 1)[-1]
                result[key] = (f"{screen.name or device.label or display_name} · {display_name}" if screen.name or device.label else display_name,
                               level, reason)
        finally:
            ddc.DestroyPhysicalMonitors(count, physical)
    return result
