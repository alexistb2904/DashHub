import asyncio
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

SERVER = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(SERVER))

from dashhub.builtin import brightness
from dashhub.builtin.monitor_inputs import parse_sources, source_value, input_choices, linux_input_value, switch_input

assert parse_sources('prot(monitor)vcp(10 60(0f 11 12) D6(01 04))') == [15, 17, 18]
assert parse_sources('vcp(10 60 D6(01))') == []
assert linux_input_value('VCP 60 SNC x11\n') == 17
assert linux_input_value('VCP 60 ERR') is None
assert source_value('0x11') == 17
assert source_value('15') == 15
for invalid in ('', '0', '-1', '65536', 'all', '17;echo hi', True, 17.5):
    try:
        source_value(invalid)
    except ValueError:
        pass
    else:
        raise AssertionError(f'Accepted invalid source {invalid!r}')
assert [x['value'] for x in input_choices([15,17], 17)] == ['0x0F','0x11']
assert any(x['value'] == '0x1B' for x in input_choices([], 27))

async def test_action():
    host = SimpleNamespace(set_state=lambda *_: None, kick=lambda *_:None)
    plugin = brightness.Brightness(host, None)
    await plugin.start()
    back = {'one': ('Monitor', 15, [15, 17])}
    with patch('dashhub.builtin.monitor_inputs.input_displays', return_value=back), patch('dashhub.builtin.monitor_inputs.write_input', return_value=True) as write:
        await plugin.set_input('one', '0x11')
        write.assert_called_once_with('one', 17)
        for display, source in [('all', '0x11'),('missing','0x11'),('one','0x12')]:
            try:
                await plugin.set_input(display, source)
            except ValueError:
                pass
            else:
                raise AssertionError('Accepted unrelated display/source')
        assert write.call_count == 1
    with patch('dashhub.builtin.monitor_inputs.input_displays',return_value=back), patch('dashhub.builtin.monitor_inputs.write_input',return_value=False):
        try:
            await plugin.set_input('one', '0x11')
        except ValueError:
            pass
        else:
            raise AssertionError('Ignored failed switch')

asyncio.run(test_action())
print('monitor inputs: ok')

# An NC VCP reply may report max=0, unlike continuous brightness.
from dashhub.platform.macos.ddc import Screens, parse_reply, set_packet
assert parse_reply(bytes([0x6E, 0x88, 2, 0, 0x60, 0, 0, 0, 0, 17, 0]), 0x60) == (17, 0)

class FakeDDC:
    def __init__(self):
        self.writes = []
        self.cf = SimpleNamespace(CFRelease=lambda _: None)
    def services(self):
        return ['screen']
    def write(self, service, packet):
        self.writes.append(packet)
        return True
    def read(self, service):
        return bytes([0x6E, 0x88, 2, 0, 0x60, 0, 0, 0, 0, 17, 0])

native = FakeDDC()
screens = Screens(native, sleep=lambda _: None)
assert screens.get_input() == 17
assert screens.set_input(15)
assert native.writes[-1] == set_packet(0x60, 15)
# A second physical service must never be guessed by list position.
screens.found = ['screen', 'other']
assert screens.get_input() is None and not screens.set_input(15)

from tempfile import TemporaryDirectory
from dashhub.builtin import monitor_inputs
with TemporaryDirectory() as root:
    drm = Path(root) / 'card0-DP-1'
    drm.mkdir()
    (drm / 'status').write_text('connected')
    (drm / 'edid').write_bytes(b'test-monitor')
    bus = Path(root) / 'i2c-7'
    bus.mkdir()
    # Mock sysfs' ddc symlink so the fixture works on Windows CI too.
    resolve = Path.resolve
    def resolve_bus(path, *args, **kwargs):
        return bus if path == drm / 'ddc' else resolve(path, *args, **kwargs)
    calls=[]
    def command(*args):
        calls.append(args)
        if 'getvcp' in args: return 'VCP 60 SNC x0f\n'
        if 'capabilities' in args: return 'Unparsed capabilities string: (vcp(60(0f 11)))'
        if 'setvcp' in args: return ''
    real_path = Path
    with patch.object(monitor_inputs, 'Path', lambda _: real_path(root)), patch.object(monitor_inputs.xdg, 'which', return_value='/usr/bin/ddcutil'), patch.object(monitor_inputs,'command',command), patch.object(type(drm),'resolve',resolve_bus):
        found = monitor_inputs.linux_inputs()
        assert len(found)==1
        key=next(iter(found))
        assert found[key] == ('DP-1', 15, [15,17])
        assert key in monitor_inputs.linux_inputs(key, 17)
        assert calls[-1] == ('/usr/bin/ddcutil','--bus','7','--noverify','setvcp','60','17')
        assert not monitor_inputs.linux_inputs(key, 18)
        (drm / 'edid').write_bytes(b'different-monitor')
        assert not monitor_inputs.linux_inputs(key, 17)
print('monitor transports: ok')
