import ctypes as c
import uuid

WIDE, HIGH = 64, 36
OK, TIMEOUT, FULL = 0, 0x887A0027, 0x887A0022


def small(pixels, wide, high, pitch=0):
    from PIL import Image

    return Image.frombuffer("RGB", (wide, high), pixels, "raw", "BGRX", pitch, 1).resize((WIDE, HIGH), Image.BOX)


def unlocked():
    user = c.WinDLL("user32")
    user.OpenInputDesktop.restype, user.CloseDesktop.argtypes = c.c_void_p, [c.c_void_p]
    desktop = user.OpenInputDesktop(0, False, 1)
    return bool(desktop and user.CloseDesktop(desktop))


class Shrunk:
    """The screen, made small by Windows itself. Works everywhere, reads the whole screen each time."""

    def __init__(self):
        self.user, self.gdi = c.WinDLL("user32"), c.WinDLL("gdi32")
        for lib, name, back, *takes in (
                (self.user, "GetDC", c.c_void_p, c.c_void_p), (self.user, "ReleaseDC", c.c_int, c.c_void_p, c.c_void_p),
                (self.gdi, "CreateCompatibleDC", c.c_void_p, c.c_void_p), (self.gdi, "CreateCompatibleBitmap", c.c_void_p, c.c_void_p, c.c_int, c.c_int),
                (self.gdi, "SelectObject", c.c_void_p, c.c_void_p, c.c_void_p), (self.gdi, "SetStretchBltMode", c.c_int, c.c_void_p, c.c_int),
                (self.gdi, "DeleteObject", c.c_int, c.c_void_p), (self.gdi, "DeleteDC", c.c_int, c.c_void_p),
                (self.gdi, "StretchBlt", c.c_int, c.c_void_p, *[c.c_int] * 4, c.c_void_p, *[c.c_int] * 4, c.c_uint32),
                (self.gdi, "GetDIBits", c.c_int, c.c_void_p, c.c_void_p, c.c_uint, c.c_uint, c.c_void_p, c.c_void_p, c.c_uint)):
            getattr(lib, name).restype, getattr(lib, name).argtypes = back, takes
        self.wide, self.high = WIDE * 4, HIGH * 4
        self.screen = self.user.GetDC(None)
        self.memory = self.gdi.CreateCompatibleDC(self.screen)
        self.bitmap = self.gdi.CreateCompatibleBitmap(self.screen, self.wide, self.high)
        self.old = self.gdi.SelectObject(self.memory, self.bitmap)
        # Keeps one pixel out of many. The default mode mixes them bit by bit, which darkens the picture.
        self.gdi.SetStretchBltMode(self.memory, 3)
        self.head = (c.c_uint32 * 12)(40, self.wide, 2 ** 32 - self.high, 1 | 32 << 16)
        self.pixels = c.create_string_buffer(self.wide * self.high * 4)

    def grab(self, area):
        # A locked session has no screen to read, and this says so by failing.
        if not self.gdi.StretchBlt(self.memory, 0, 0, self.wide, self.high, self.screen, area["left"], area["top"], area["width"], area["height"], 0x00CC0020) \
                or not self.gdi.GetDIBits(self.memory, self.bitmap, 0, self.high, self.pixels, self.head, 0):
            raise OSError("the screen can't be read")
        return small(self.pixels.raw, self.wide, self.high)

    def close(self):
        self.gdi.SelectObject(self.memory, self.old)
        self.gdi.DeleteObject(self.bitmap)
        self.gdi.DeleteDC(self.memory)
        self.user.ReleaseDC(None, self.screen)


class Rect(c.Structure):
    _fields_ = [(k, c.c_long) for k in ("left", "top", "right", "bottom")]


class OutputDesc(c.Structure):
    _fields_ = [("name", c.c_wchar * 32), ("area", Rect), ("attached", c.c_int), ("rotation", c.c_uint), ("monitor", c.c_void_p)]


class FrameInfo(c.Structure):
    _fields_ = [("presented", c.c_int64), ("mouse", c.c_int64), ("frames", c.c_uint), ("coalesced", c.c_int), ("masked", c.c_int),
                ("x", c.c_long), ("y", c.c_long), ("visible", c.c_int), ("metadata", c.c_uint), ("shape", c.c_uint)]


class TextureDesc(c.Structure):
    _fields_ = [(k, c.c_uint) for k in ("width", "height", "mips", "array", "format", "samples", "quality", "usage", "bind", "cpu", "misc")]


class Box(c.Structure):
    _fields_ = [(k, c.c_uint) for k in ("left", "top", "front", "right", "bottom", "back")]


class Mapped(c.Structure):
    _fields_ = [("data", c.c_void_p), ("pitch", c.c_uint), ("depth", c.c_uint)]


def guid(text):
    return (c.c_byte * 16).from_buffer_copy(uuid.UUID(text).bytes_le)


FACTORY, OUTPUT1, TEXTURE = (guid(x) for x in ("770aae78-f26f-4dba-a829-253c83d1b387", "00cddea8-939b-4b83-a340-a685226666cc", "6f15aaf2-d208-4e89-9ab4-489535d34f9c"))


class Com:
    """A Windows object called by the place of its method in its table."""

    def __init__(self, pointer):
        self.pointer = pointer

    def call(self, place, *args, back=c.c_long):
        table = c.cast(self.pointer, c.POINTER(c.POINTER(c.c_void_p))).contents
        kinds = [c.c_void_p if isinstance(a, (Com, type(None))) else type(a) if isinstance(a, c._SimpleCData) else c.c_void_p for a in args]
        out = c.WINFUNCTYPE(back, c.c_void_p, *kinds)(table[place])(
            self.pointer, *(a.pointer if isinstance(a, Com) else a if a is None or isinstance(a, c._SimpleCData) else c.cast(a, c.c_void_p) for a in args))
        return out & 0xFFFFFFFF if back is c.c_long else out

    def make(self, place, *args):
        made = c.c_void_p()
        if (said := self.call(place, *args, c.pointer(made))) != OK or not made:
            raise (Full if said == FULL else OSError)(f"the graphics card can't share the screen ({said:#x})")
        return Com(made)

    def drop(self):
        if self.pointer:
            self.call(2, back=c.c_ulong)
        self.pointer = None


class Full(OSError):
    """Four programs already capture the screen, the most Windows allows."""


class Shared:
    """The screen as the graphics card already has it, made small by the card. Costs next to nothing, and nothing at all while the picture stays the same."""

    def __init__(self, area):
        self.kept, self.picture = [], None
        self.area = {k: area[k] for k in ("left", "top", "width", "height")}
        try:
            self._open()
        except BaseException:
            self.close()
            raise

    def _keep(self, thing):
        self.kept.append(thing)
        return thing

    def _open(self):
        made = c.c_void_p()
        if c.WinDLL("dxgi").CreateDXGIFactory1(FACTORY, c.byref(made)) != OK:
            raise OSError("no graphics card")
        factory = self._keep(Com(made))
        adapter, output, desc = self._find(factory)
        # A turned screen comes lying on its side: the other way reads it straight.
        if desc.rotation > 1:
            raise OSError("a turned screen")
        device, context = c.c_void_p(), c.c_void_p()
        create = c.WinDLL("d3d11").D3D11CreateDevice
        create.argtypes = [c.c_void_p, c.c_uint, c.c_void_p, c.c_uint, c.c_void_p, c.c_uint, c.c_uint, c.c_void_p, c.c_void_p, c.c_void_p]
        if create(adapter.pointer, 0, None, 0, None, 0, 7, c.byref(device), None, c.byref(context)) != OK:
            raise OSError("no graphics card")
        self.device, self.context = self._keep(Com(device)), self._keep(Com(context))
        self.screen = self._keep(self._keep(output.make(0, OUTPUT1)).make(22, self.device))
        self.origin = desc.area
        wide, high = self.area["width"], self.area["height"]
        self.level = max(0, min(wide // WIDE, high // HIGH).bit_length() - 2)
        self.wide, self.high = max(1, wide >> self.level), max(1, high >> self.level)
        self.whole = self._texture(wide, high, self.level + 1, bind=0x28, misc=1)
        self.view = self._keep(self.device.make(7, self.whole, None))
        self.out = self._texture(self.wide, self.high, 1, usage=3, cpu=0x20000)

    def _find(self, factory):
        for a in range(16):
            adapter = c.c_void_p()
            if factory.call(7, c.c_uint(a), c.pointer(adapter)) != OK:
                break
            adapter = self._keep(Com(adapter))
            for o in range(16):
                output = c.c_void_p()
                if adapter.call(7, c.c_uint(o), c.pointer(output)) != OK:
                    break
                output, desc = self._keep(Com(output)), OutputDesc()
                output.call(7, c.pointer(desc))
                r = desc.area
                if desc.attached and r.left <= self.area["left"] and r.top <= self.area["top"] and r.right >= self.area["left"] + self.area["width"] \
                        and r.bottom >= self.area["top"] + self.area["height"]:
                    return adapter, output, desc
        raise OSError("no such screen")

    def _texture(self, wide, high, mips, usage=0, bind=0, cpu=0, misc=0):
        return self._keep(self.device.make(5, c.pointer(TextureDesc(wide, high, mips, 1, 87, 1, 0, usage, bind, cpu, misc)), None))

    def grab(self):
        """The last picture, the same object as before when nothing moved."""
        info, resource = FrameInfo(), c.c_void_p()
        said = self.screen.call(8, c.c_uint(0 if self.picture else 500), c.pointer(info), c.pointer(resource))
        if said == TIMEOUT:
            if not self.picture:
                raise OSError("the screen shows nothing yet")
            return self.picture
        if said != OK:
            raise OSError(f"the screen changed hands ({said:#x})")
        resource, frame = Com(resource), None
        try:
            # Only the mouse moved.
            if not info.presented and self.picture:
                return self.picture
            frame = resource.make(0, TEXTURE)
            x, y = self.area["left"] - self.origin.left, self.area["top"] - self.origin.top
            box = Box(x, y, 0, x + self.area["width"], y + self.area["height"], 1)
            self.context.call(46, self.whole, c.c_uint(0), c.c_uint(0), c.c_uint(0), c.c_uint(0), frame, c.c_uint(0), c.pointer(box), back=None)
            self.context.call(54, self.view, back=None)
            self.context.call(46, self.out, c.c_uint(0), c.c_uint(0), c.c_uint(0), c.c_uint(0), self.whole, c.c_uint(self.level), None, back=None)
            mapped = Mapped()
            if self.context.call(14, self.out, c.c_uint(0), c.c_uint(1), c.c_uint(0), c.pointer(mapped)) != OK:
                raise OSError("the graphics card kept its picture")
            pixels = c.string_at(mapped.data, mapped.pitch * self.high)
            self.context.call(15, self.out, c.c_uint(0), back=None)
        finally:
            if frame:
                frame.drop()
            resource.drop()
            self.screen.call(14)
        self.picture = small(pixels, self.wide, self.high, mapped.pitch)
        return self.picture

    def close(self):
        while self.kept:
            self.kept.pop().drop()
