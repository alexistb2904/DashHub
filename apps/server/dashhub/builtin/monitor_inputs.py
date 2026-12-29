"""Physical monitor input selection using the same DDC/CI transport as brightness."""
import hashlib
import re
import sys
from pathlib import Path

from ..platform import xdg
from .brightness import command

# MCCS VCP 0x60. USB-C and other vendor-specific inputs are not standardized.
INPUT_NAMES = {1: 'VGA 1', 2: 'VGA 2', 3: 'DVI 1', 4: 'DVI 2', 15: 'DisplayPort 1',
               16: 'DisplayPort 2', 17: 'HDMI 1', 18: 'HDMI 2'}
COMMON = [15, 16, 17, 18]


def parse_sources(capabilities):
    found = re.search(r'(?:^|[\s(])60\s*\(([^()]*)\)', capabilities or '', re.I)
    if not found:
        return []
    return list(dict.fromkeys(int(item, 16) for item in found[1].split() if re.fullmatch(r'[0-9a-f]{2}', item, re.I) and int(item, 16)))


def source_value(value):
    if isinstance(value, bool) or not re.fullmatch(r'(?:0[xX][0-9a-fA-F]{1,4}|[0-9]{1,5})', str(value)):
        raise ValueError('Invalid monitor input')
    number = int(str(value), 16 if str(value).lower().startswith('0x') else 10)
    if not 1 <= number <= 65535:
        raise ValueError('Invalid monitor input')
    return number


def input_choices(sources, current):
    codes = sorted(set(sources or COMMON) | ({current} if current else set()))
    return [{'value': f'0x{v:02X}', 'label': f'{INPUT_NAMES[v]} (0x{v:02X})' if v in INPUT_NAMES else f'0x{v:02X}'} for v in codes]


def linux_input_value(output):
    match = re.search(r'^VCP\s+60\s+(?:SNC|NC)\s+x([0-9a-f]{2})\s*$', output or '', re.I | re.M)
    return int(match[1], 16) if match and int(match[1],16) else None


def linux_inputs(target=None, source=None):
    exe = xdg.which('ddcutil')
    result = {}
    if not exe:
        return result
    for path in sorted(Path('/sys/class/drm').glob('card*-*')):
        try:
            if (path / 'status').read_text().strip() != 'connected' or re.search(r'-(?:eDP|LVDS|DSI)-', path.name):
                continue
            edid = (path / 'edid').read_bytes()
            if not edid:
                continue
            identity = hashlib.sha256(edid).hexdigest()[:16]
            key = f'ddc_{path.name}_{identity}'
            if target is not None and target != key:
                continue
            bus = (path / 'ddc').resolve().name
            if not re.fullmatch(r'i2c-\d+', bus):
                continue
        except OSError:
            continue
        args = (exe, '--bus', bus.removeprefix('i2c-'))
        current = linux_input_value(command(*args, '--terse', 'getvcp', '60'))
        if current is None:
            continue
        # verbose output includes the raw MCCS capabilities string. If a
        # monitor does not return it, offer typical ports and manual codes.
        caps = command(*args, '--verbose', 'capabilities') or ''
        supported = parse_sources(caps)
        if source is not None:
            if supported and source not in set(supported) | {current}:
                continue
            if command(*args, '--noverify', 'setvcp', '60', str(source)) is None:
                continue
        result[key] = (path.name.partition('-')[2], current, supported)
    return result


def mac_inputs(target=None, source=None):
    from Quartz import CGDisplayIsBuiltin, CGGetOnlineDisplayList
    from ..platform.macos.ddc import screens
    status, displays, _ = CGGetOnlineDisplayList(32, None, None)
    if status:
        return {}
    external = [d for d in displays if not CGDisplayIsBuiltin(d)]
    # The current DCP backend identifies services by index, not EDID. Avoid
    # controlling the wrong monitor when several externals are attached.
    if len(external) != 1:
        return {}
    key = f'mac_{external[0]:x}'
    if target is not None and target != key:
        return {}
    screens.recount(1, refresh=True)
    current = screens.get_input()
    if current is None or (source is not None and not screens.set_input(source)):
        return {}
    return {key: ('External display', current, [])}


def input_displays(target=None):
    if sys.platform == 'win32':
        from .brightness_windows import windows_inputs
        return windows_inputs(target)
    if sys.platform == 'darwin':
        return mac_inputs(target)
    return linux_inputs(target)


def write_input(display, source):
    if sys.platform == 'win32':
        from .brightness_windows import windows_inputs
        return display in windows_inputs(display, source)
    if sys.platform == 'darwin':
        return display in mac_inputs(display, source)
    return display in linux_inputs(display, source)


def switch_input(display, source):
    try:
        source = source_value(source)
    except ValueError:
        return False
    if not isinstance(display, str) or not display or display == 'all':
        return False
    found = input_displays(display).get(display)
    if not found:
        return False
    _, current, sources = found
    if sources and source not in set(sources) | {current}:
        return False
    # Do not retry or pretend a read-back succeeded: switching away can cut
    # the DDC/CI channel. A successful driver write only confirms submission.
    return source == current or write_input(display, source)
