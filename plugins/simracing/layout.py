"""Named fields at fixed offsets, read in one go. "gear@16i core@152f4 track@134u33" is an int, four floats and 33 UTF-16 characters."""
import re
import struct

SPEC = re.compile(r"(\w+)@(\d+)([a-zA-Z?])(\d*)")


def text(raw, wide=False):
    decoded = raw.decode("utf-16-le" if wide else "utf-8", "replace") if wide or raw.isascii() else _legacy(raw)
    return "".join(c for c in decoded.split("\0")[0] if c.isprintable()).strip()


def _legacy(raw):
    raw = raw.split(b"\0")[0]
    try:
        return raw.decode()
    except UnicodeDecodeError:
        return raw.decode("cp1252", "replace")


class Layout:
    def __init__(self, spec):
        form, at, self.fields = "<", 0, []
        i = 0
        for name, offset, kind, count in sorted(((n, int(o), k, int(c or 1)) for n, o, k, c in SPEC.findall(spec)), key=lambda f: f[1]):
            if offset < at:
                raise ValueError(f"{name} overlaps the field before it")
            packed = f"{count * 2}s" if kind == "u" else f"{count}s" if kind == "s" else f"{count}{kind}"
            form += f"{offset - at}x{packed}"
            at = offset + struct.calcsize("<" + packed)
            values = 1 if kind in "us" else count
            self.fields.append((name, i, i + values, kind))
            i += values
        self.struct = struct.Struct(form)
        self.size = at

    def read(self, data, base=0):
        values = self.struct.unpack_from(data, base)
        return {name: text(values[start], kind == "u") if kind in "us" else values[start] if end - start == 1 else values[start:end]
                for name, start, end, kind in self.fields}
