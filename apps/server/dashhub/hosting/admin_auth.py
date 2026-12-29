"""Who may open the editor of a DashHub server from another device.

The first time the server starts it prints a one-time setup code in its log. Whoever has the code (so whoever can read
the server's log) sets the admin password in the browser. After that the password opens a session, kept in an
HttpOnly cookie sent only over HTTPS. Passwords are stored as scrypt hashes, sessions as SHA-256 hashes."""

import hashlib
import hmac
import ipaddress
import secrets
import time

from ..core.paths import read_json, write_json

COOKIE = "dashhub_admin"
SESSION_DAYS = 30
MAX_SESSIONS = 32
MIN_PASSWORD = 10
CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
SCRYPT = {"n": 2 ** 14, "r": 8, "p": 1, "dklen": 32}
TAILSCALE = ipaddress.ip_network("100.64.0.0/10")


def _code():
    raw = "".join(secrets.choice(CODE_ALPHABET) for _ in range(12))
    return f"{raw[:4]}-{raw[4:8]}-{raw[8:]}"


def _digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def hash_password(password, salt=None):
    salt = salt or secrets.token_bytes(16)
    key = hashlib.scrypt(password.encode(), salt=salt, maxmem=64 * 1024 * 1024, **SCRYPT)
    return {"salt": salt.hex(), "hash": key.hex(), **{k: v for k, v in SCRYPT.items() if k != "dklen"}}


def check_password(password, stored):
    if not isinstance(stored, dict) or not stored.get("salt"):
        return False
    try:
        key = hashlib.scrypt(password.encode(), salt=bytes.fromhex(stored["salt"]), n=stored["n"], r=stored["r"], p=stored["p"],
                             dklen=32, maxmem=64 * 1024 * 1024)
    except (ValueError, KeyError, TypeError):
        return False
    return hmac.compare_digest(key.hex(), stored["hash"])


def network_allowed(ip, scope):
    if scope == "any":
        return True
    try:
        address = ipaddress.ip_address(ip or "")
    except ValueError:
        return False
    if address.is_loopback:
        return True
    if scope == "local":
        return False
    return (address.is_private and not address.is_link_local) or (address.version == 4 and address in TAILSCALE)


class Limits:
    FAILS, WINDOW, LOCKOUT = 10, 600.0, 900.0

    def __init__(self):
        self.fails, self.locked = {}, {}

    def blocked(self, ip, now=None):
        now = time.monotonic() if now is None else now
        until = self.locked.get(ip)
        if until and until > now:
            return int(until - now) + 1
        self.locked.pop(ip, None)
        return 0

    def failed(self, ip, now=None):
        now = time.monotonic() if now is None else now
        times = [t for t in self.fails.get(ip, ()) if now - t < self.WINDOW] + [now]
        self.fails[ip] = times
        if len(times) >= self.FAILS:
            self.locked[ip] = now + self.LOCKOUT
            self.fails.pop(ip, None)
        while len(self.fails) > 1024:
            self.fails.pop(next(iter(self.fails)))

    def succeeded(self, ip):
        self.fails.pop(ip, None)


class AdminAuth:
    def __init__(self, path, *, clock=time.time):
        self.path, self.clock = path, clock
        self.limits = Limits()
        self._seen = None
        self.data = {"sessions": {}}
        self._fresh()
        self._setup_code = None

    def _fresh(self):
        """`admin reset` and `admin sessions` change the file under a running server: it takes them at once."""
        try:
            stat = self.path.stat()
        except OSError:
            return
        # Every write replaces the file, so a new inode tells a change even where mtimes are coarse.
        seen = (stat.st_ino, stat.st_mtime_ns)
        if seen != self._seen:
            self._seen = seen
            data = read_json(self.path, {})
            self.data = data if isinstance(data, dict) else {}
            self.data.setdefault("sessions", {})

    def save(self):
        write_json(self.path, self.data)
        try:
            self.path.chmod(0o600)
            stat = self.path.stat()
            self._seen = (stat.st_ino, stat.st_mtime_ns)
        except OSError:
            pass

    @property
    def configured(self):
        self._fresh()
        return bool(self.data.get("password"))

    def setup_code(self, *, new=False, saved=None):
        if self.configured and not new:
            return None
        # Only the hash is kept. The code saved in setup-code.txt survives a restart and the reset command's code,
        # as long as it still matches. Otherwise a new one replaces it.
        if not new and not self._setup_code and saved and hmac.compare_digest(_digest(saved.strip()), (self.data.get("setup") or {}).get("hash", "")):
            self._setup_code = saved.strip()
        if new or not self._setup_code:
            code = _code()
            self.data["setup"] = {"hash": _digest(code), "at": self.clock()}
            self.save()
            self._setup_code = code
        return self._setup_code

    def reset(self):
        self._fresh()
        self.data.pop("password", None)
        self.data["sessions"] = {}
        return self.setup_code(new=True)

    def setup(self, code, password):
        self._fresh()
        setup = self.data.get("setup")
        given = str(code or "").strip().upper().replace(" ", "")
        if len(given) == 12:
            given = f"{given[:4]}-{given[4:8]}-{given[8:]}"
        if self.configured or not setup or not hmac.compare_digest(_digest(given), setup.get("hash", "")):
            raise PermissionError("code")
        if not isinstance(password, str) or len(password) < MIN_PASSWORD:
            raise ValueError("password")
        self.data["password"] = hash_password(password)
        self.data.pop("setup", None)
        self.save()
        return self.open_session()

    def login(self, password):
        if not self.configured or not isinstance(password, str) or not check_password(password, self.data["password"]):
            raise PermissionError("password")
        return self.open_session()

    def change_password(self, current, new):
        self._fresh()
        if not check_password(str(current or ""), self.data.get("password")):
            raise PermissionError("password")
        if not isinstance(new, str) or len(new) < MIN_PASSWORD:
            raise ValueError("password")
        self.data["password"] = hash_password(new)
        self.data["sessions"] = {}
        self.save()
        return self.open_session()

    def open_session(self, label=""):
        self._fresh()
        token = secrets.token_urlsafe(32)
        now = self.clock()
        sessions = {k: v for k, v in self.data["sessions"].items() if v.get("expires", 0) > now}
        while len(sessions) >= MAX_SESSIONS:
            sessions.pop(min(sessions, key=lambda k: sessions[k].get("at", 0)))
        sessions[_digest(token)] = {"at": now, "expires": now + SESSION_DAYS * 86400, "label": str(label)[:80]}
        self.data["sessions"] = sessions
        self.save()
        return token

    def session(self, token):
        if not isinstance(token, str) or not 20 <= len(token) <= 100:
            return False
        self._fresh()
        found = self.data["sessions"].get(_digest(token))
        return bool(found and found.get("expires", 0) > self.clock())

    def close_session(self, token):
        self._fresh()
        if isinstance(token, str) and self.data["sessions"].pop(_digest(token), None):
            self.save()

    def close_all(self):
        self._fresh()
        self.data["sessions"] = {}
        self.save()

    def count(self):
        self._fresh()
        now = self.clock()
        return sum(1 for v in self.data["sessions"].values() if v.get("expires", 0) > now)
