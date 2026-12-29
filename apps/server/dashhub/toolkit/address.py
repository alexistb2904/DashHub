"""Where an extension may send a password or a key: over http it can be read on the way. Two rules, kept apart on purpose."""
import ipaddress
from urllib.parse import urlsplit

# The names a home router, mDNS or Tailscale gives out: any other name with a dot can lead outside, where http is read on the way.
HOME_NAMES = (".local", ".lan", ".home", ".internal", ".home.arpa", ".localdomain", ".fritz.box", ".ts.net")
TAILSCALE = ipaddress.ip_network("100.64.0.0/10")


def local(host):
    """The strict rule: http only to a home name, a private address or a Tailscale one."""
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return "." not in host or host.endswith(HOME_NAMES)
    return ip.is_private or ip.is_loopback or ip.is_link_local or ip in TAILSCALE


def server_url(text):
    """The server address as a base without a trailing slash, or "" when the API key must not be sent there.
    The loose rule: http to any name, and to a numeric address only when it is private."""
    text = str(text or "").strip().rstrip("/")
    try:
        parts = urlsplit(text)
    except ValueError:
        return ""
    if parts.scheme not in ("http", "https") or not parts.hostname or parts.username or parts.query or parts.fragment:
        return ""
    if parts.scheme == "http":
        # over http the key can be read on the way: refuse a public address typed as a number
        try:
            ip = ipaddress.ip_address(parts.hostname)
        except ValueError:
            return text
        if not (ip.is_private or ip.is_loopback or ip.is_link_local):
            return ""
    return text
