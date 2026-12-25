"""The OSC 1.0 format: an address, a list of types, the values. Everything read here comes from the network."""
import math
import struct

MAX_PACKET = 65507
MAX_ARGS = 64
MAX_DEPTH = 4
MAX_MESSAGES = 256


class Blob(bytes):
    pass


def _pad(raw):
    return raw + b"\0" * (4 - len(raw) % 4)


def valid_address(address):
    return isinstance(address, str) and 1 < len(address) <= 255 and address[0] == "/" and all(32 < ord(c) < 127 and c not in "#,*?[]{}" for c in address)


def pack(address, args=()):
    if not valid_address(address) or len(args) > MAX_ARGS:
        raise ValueError(address)
    types, body = ",", b""
    for a in args:
        if a is True or a is False:
            types += "T" if a else "F"
        elif isinstance(a, int):
            big = not -2**31 <= a < 2**31
            types += "h" if big else "i"
            body += struct.pack(">q" if big else ">i", max(-2**63, min(2**63 - 1, a)))
        elif isinstance(a, float):
            types += "f"
            body += struct.pack(">f", a if math.isfinite(a) and abs(a) < 3e38 else 0.0)
        elif isinstance(a, bytes):
            types += "b"
            body += struct.pack(">i", len(a)) + a + b"\0" * (-len(a) % 4)
        else:
            types += "s"
            body += _pad(str(a).replace("\0", "").encode())
    out = _pad(address.encode()) + _pad(types.encode()) + body
    if len(out) > MAX_PACKET:
        raise ValueError("too long")
    return out


def _text(data, at):
    end = data.index(b"\0", at)
    return data[at:end].decode("utf-8", "replace"), end + 4 - end % 4


def _message(data):
    address, at = _text(data, 0)
    if not valid_address(address):
        raise ValueError("address")
    if at >= len(data):
        return address, []
    types, at = _text(data, at)
    if not types.startswith(",") or len(types) > 1 + MAX_ARGS:
        raise ValueError("types")
    args = []
    for kind in types[1:]:
        if kind in "TFNI":
            args.append({"T": True, "F": False, "N": None, "I": math.inf}[kind])
        elif kind in "ifhdtcrm":
            form = {"i": ">i", "f": ">f", "h": ">q", "d": ">d", "t": ">Q", "c": ">I", "r": ">I", "m": ">I"}[kind]
            args.append(struct.unpack_from(form, data, at)[0])
            at += struct.calcsize(form)
        elif kind in "sS":
            value, at = _text(data, at)
            args.append(value)
        elif kind == "b":
            size = struct.unpack_from(">i", data, at)[0]
            if not 0 <= size <= len(data) - at - 4:
                raise ValueError("blob")
            args.append(Blob(data[at + 4:at + 4 + size]))
            at += 4 + size + -size % 4
        elif kind not in "[]":
            raise ValueError("type")
    return address, args


def unpack(data, depth=0):
    """The messages of a packet, in order. Raises ValueError on anything that is not OSC."""
    try:
        if not data.startswith(b"#bundle\0"):
            return [_message(data)]
        if depth >= MAX_DEPTH:
            raise ValueError("depth")
        out, at = [], 16
        while at < len(data) and len(out) < MAX_MESSAGES:
            size = struct.unpack_from(">i", data, at)[0]
            if not 0 < size <= len(data) - at - 4:
                raise ValueError("size")
            out += unpack(data[at + 4:at + 4 + size], depth + 1)
            at += 4 + size
        return out
    except (struct.error, IndexError, ValueError) as e:
        raise ValueError(str(e)) from None
