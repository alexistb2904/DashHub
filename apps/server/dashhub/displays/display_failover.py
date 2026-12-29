"""The optional, reciprocal LAN address used by a loaded dashboard to find its backup."""
from ipaddress import IPv4Address, IPv4Network
from urllib.parse import urlsplit

NETWORKS = tuple(IPv4Network(value) for value in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "100.64.0.0/10"))
READY_PATH = "/api/display-ready"
READY_MARKER = "dashhub-display-ready-v1"


def origin(value):
    """Accept an empty setting or a bare HTTP(S) origin on a private IPv4 network."""
    if not isinstance(value, str) or len(value) > 160:
        return None
    value = value.strip()
    if not value:
        return ""
    if any(ord(c) < 33 or ord(c) > 126 or c in "\\?#" for c in value):
        return None
    try:
        parts = urlsplit(value if "://" in value else "http://" + value)
        if parts.scheme not in ("http", "https") or parts.path not in ("", "/") or parts.username is not None:
            return None
        ip = IPv4Address(parts.hostname or "")
        port = parts.port
    except ValueError:
        return None
    if not any(ip in network for network in NETWORKS) or port == 0:
        return None
    return f"{parts.scheme}://{ip}" + (f":{port}" if port and port != (443 if parts.scheme == "https" else 80) else "")
