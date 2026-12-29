"""Unread mail counts over IMAP. Only STATUS is sent: no mailbox is selected, no message is read or marked as read."""

import asyncio
import base64
import re
import socket
import ssl
import time
from functools import lru_cache

from dashhub.stream_deck import keyart
from dashhub.api import Plugin, action, field, preset

# The tests put fake servers here, None is the real one.
IMAP4 = IMAP4_SSL = None
clock = time.monotonic
wall = time.time

TIMEOUT = 20
ACCOUNTS = (1, 2, 3)
PROVIDERS = {
    "gmail": ("imap.gmail.com", "mail.gmail"),
    "outlook": ("outlook.office365.com", "mail.outlook"),
    "icloud": ("imap.mail.me.com", "mail.icloud"),
    "yahoo": ("imap.mail.yahoo.com", "mail.yahoo"),
    "fastmail": ("imap.fastmail.com", "mail.fastmail"),
    "other": ("", "mail.other"),
}


class AuthFailed(Exception):
    pass


class Failure(Exception):
    pass


def utf7(name):
    """A folder name in IMAP's modified UTF-7. A name that is already encoded is kept as it is."""
    if all(" " <= c <= "~" for c in name):
        return name if re.fullmatch(r"(?:[^&]|&-|&[A-Za-z0-9+,]+-)*", name) else name.replace("&", "&-")
    out, run = [], []

    def flush():
        if run:
            packed = base64.b64encode("".join(run).encode("utf-16-be")).decode().rstrip("=").replace("/", ",")
            out.append(f"&{packed}-")
            run.clear()

    for c in name:
        if " " <= c <= "~":
            flush()
            out.append("&-" if c == "&" else c)
        else:
            run.append(c)
    flush()
    return "".join(out)


def quoted(name):
    if any(c in name for c in "\r\n\0"):
        raise ValueError(name)
    return '"' + utf7(name).replace("\\", "\\\\").replace('"', '\\"') + '"'


def counts(data):
    """`[b'"INBOX" (MESSAGES 12 UNSEEN 3)']` -> {"MESSAGES": 12, "UNSEEN": 3}. A literal folder name comes as a tuple."""
    text = b" ".join(b" ".join(x) if isinstance(x, tuple) else x for x in data if x).decode("utf-8", "replace")
    found = re.search(r"\(([^()]*)\)\s*$", text)
    if not found:
        raise ValueError(text)
    words = found[1].split()
    return {k.upper(): int(v) for k, v in zip(words[::2], words[1::2]) if v.isdigit()}


# Loading the system's certificates takes about 50 ms of CPU, so every check shares one context.
@lru_cache(maxsize=1)
def tls():
    return ssl.create_default_context()


def connect(host, port):
    import imaplib

    context = tls()
    try:
        if port == 143:
            box = (IMAP4 or imaplib.IMAP4)(host, port, timeout=TIMEOUT)
            try:
                box.starttls(ssl_context=context)
            except (imaplib.IMAP4.error, ssl.SSLError, OSError) as e:
                try:
                    box.shutdown()
                except OSError:
                    pass
                if isinstance(e, ssl.SSLCertVerificationError):
                    raise
                raise Failure("mail.no_starttls") from None
            return box
        return (IMAP4_SSL or imaplib.IMAP4_SSL)(host, port, ssl_context=context, timeout=TIMEOUT)
    except ssl.SSLCertVerificationError:
        tls.cache_clear()
        raise Failure("mail.bad_certificate") from None
    except socket.gaierror:
        raise Failure("mail.server_not_found") from None
    except TimeoutError:
        raise Failure("mail.no_answer") from None
    except (OSError, ssl.SSLError, imaplib.IMAP4.error):
        raise Failure("mail.cant_connect") from None


def fetch(host, port, user, password, folders):
    import imaplib

    box = connect(host, port)
    try:
        try:
            if (user + password).isascii():
                box.login(user, password)
            else:
                box.authenticate("PLAIN", lambda _: f"\0{user}\0{password}".encode())
        except imaplib.IMAP4.abort:
            raise Failure("mail.cant_connect") from None
        except imaplib.IMAP4.error:
            raise AuthFailed() from None
        out = []
        for name in folders:
            try:
                kind, data = box.status(quoted(name), "(MESSAGES UNSEEN)")
                found = counts(data) if kind == "OK" else None
            except imaplib.IMAP4.abort:
                raise Failure("mail.cant_connect") from None
            except (imaplib.IMAP4.error, ValueError):
                found = None
            if found is None or "UNSEEN" not in found:
                out.append({"name": name, "unread": None, "total": None, "error": "mail.folder_not_found"})
            else:
                out.append({"name": name, "unread": found["UNSEEN"], "total": found.get("MESSAGES"), "error": None})
        return out
    except (TimeoutError, OSError):
        raise Failure("mail.no_answer") from None
    finally:
        try:
            box.logout()
        except Exception:
            pass


def account_fields(n):
    when = {"when": f"account{n}"} if n > 1 else {}
    return [
        field(f"account{n}_provider", "mail.provider", kind="select", default="gmail", setup=n == 1, help="mail.provider_help",
              choices=[[key, label] for key, (_, label) in PROVIDERS.items()], **when),
        field(f"account{n}_host", "mail.server", setup=n == 1, help="mail.server_help", **when),
        field(f"account{n}_user", "mail.user", help="mail.user_help", **when),
        field(f"account{n}_password", "mail.password", kind="secret", help="mail.password_help", **when),
        field(f"account{n}_folders", "mail.folders", kind="list", default=["INBOX"], help="mail.folders_help", **when),
        field(f"account{n}_label", "mail.label", help="mail.label_help", **when),
    ]


def server(text):
    """`host` or `host:port` -> (host, port). 993 unless told otherwise; 143 means STARTTLS."""
    text = (text or "").strip().removeprefix("imaps://").removeprefix("imap://").strip("/")
    host, _, port = text.rpartition(":") if re.search(r":\d+$", text) else (text, "", "")
    return host.strip("[]"), int(port) if port else 993


class Mail(Plugin):
    id = "mail"
    keywords = ["Gmail", "Outlook", "iCloud", "Yahoo", "Fastmail"]
    scope = "network"
    name = "mail.name"
    description = "mail.description"
    icon = "send"
    opt_in = True
    setup_help = "mail.password_help"
    on_demand = True
    interval = 30
    settings = [
        *account_fields(1),
        field("account2", "mail.second_account", kind="bool", default=False),
        *account_fields(2),
        field("account3", "mail.third_account", kind="bool", default=False),
        *account_fields(3),
        field("every", "mail.every", kind="number", default=120, min=60, max=3600, help="mail.every_help"),
        field("notify", "mail.notify", kind="bool", default=False, help="mail.notify_help"),
    ]
    widgets = [
        dict(type="mail.unread", may=["mail.check"], needs=["account1_user", "account1_password"],
             label="mail.unread_mail", icon="send", w=2, h=2, fields=[
            field("account", "mail.show", kind="select", default="all", choices=[
                ["all", "mail.all_accounts"], ["1", "mail.account_1"], ["2", "mail.account_2"], ["3", "mail.account_3"]]),
            field("breakdown", "mail.breakdown", kind="bool", default=True, help="mail.breakdown_help"),
        ]),
    ]
    stream_deck_support = {"mail.unread": "keys"}
    presets = [
        preset("mail.mail_by_account", "send", "mail.unread", w=4, h=4),
    ]

    async def start(self):
        self.lock = asyncio.Lock()
        self.results = {}
        self.blocked = set()
        self.next_at = 0
        self.checked = None
        self.publish(self._state())

    def missing_settings(self):
        return [] if self._accounts() else super().missing_settings()

    async def configure(self):
        # A save is the signal to try an account again after its password was refused.
        self.blocked.clear()
        self.results = {n: r for n, r in self.results.items() if n in self._accounts()}
        self.next_at = 0
        self.publish(self._state())

    def wanted(self):
        return bool(self.config.get("notify"))

    def _accounts(self):
        out = {}
        for n in ACCOUNTS:
            if n > 1 and not self.config.get(f"account{n}"):
                continue
            user = (self.config.get(f"account{n}_user") or "").strip()
            password = self.config.get(f"account{n}_password") or ""
            provider = self.config.get(f"account{n}_provider") or "gmail"
            preset_host, brand = PROVIDERS.get(provider, PROVIDERS["other"])
            host, port = server(self.config.get(f"account{n}_host") or preset_host)
            if not (user or password or (provider == "other" and host)):
                continue
            folders = [f.strip() for f in self.config.get(f"account{n}_folders") or [] if str(f).strip()] or ["INBOX"]
            label = (self.config.get(f"account{n}_label") or "").strip() or (self.t(brand) if provider != "other" else self.t("mail.account_n", n=n))
            missing = ("mail.enter_the_server" if not host else "mail.enter_the_user" if not user
                       else "mail.enter_the_password" if not password else None)
            out[n] = {"n": n, "host": host, "port": port, "user": user, "password": password, "folders": folders, "label": label,
                      "missing": missing}
        return out

    def every(self):
        try:
            return max(60.0, float(self.config.get("every") or 120))
        except (TypeError, ValueError):
            return 120.0

    async def poll(self):
        if clock() < self.next_at:
            return None
        await self._check()
        return self._state()

    @action("check", "mail.check_mail_now", icon="refresh")
    async def check(self):
        await self._check()
        self.publish(self._state())

    def stream_deck(self, w, wide, high):
        everything = (self.host.state.get("mail") or {}).get("accounts") or []
        accounts = [a for a in everything if w.get("account") in (None, "all") or str(a["n"]) == str(w.get("account"))]
        if not accounts:
            return keyart.away("send")
        known, check = [a for a in accounts if a.get("ok")], [{"do": "mail.check"}]
        count = sum(a.get("unread") or 0 for a in known) if known else None
        rows = ([(a["label"], a.get("unread"), a.get("error")) for a in accounts] if len(accounts) > 1
                else [(f["name"], f.get("unread"), f.get("error")) for f in accounts[0].get("folders") or []] if len(accounts[0].get("folders") or []) > 1 else [])
        head = keyart.big("…" if count is None else keyart.fmt(count), icon="alert" if any(a.get("ok") is False for a in accounts) else "send",
                          fill="on" if count else None, do=check)
        more = [keyart.big("!" if error else "…" if n is None else keyart.fmt(n), name, off=not n, do=check) for name, n, error in rows] if w.get("breakdown", True) else []
        return {"faces": [head] + more[:wide * high - 1]}

    async def _check(self):
        async with self.lock:
            accounts = self._accounts()
            before = {n: r.get("unread") for n, r in self.results.items() if r.get("ok")}
            jobs = {n: a for n, a in accounts.items() if not a["missing"] and n not in self.blocked}
            done = await asyncio.gather(*(self._one(a) for a in jobs.values()))
            for n, result in zip(jobs, done):
                self.results[n] = result
            for n, a in accounts.items():
                if a["missing"]:
                    self.results[n] = {"ok": False, "error": a["missing"]}
            self.results = {n: r for n, r in self.results.items() if n in accounts}
            self.next_at = clock() + self.every()
            self.checked = wall()
            grown = [(accounts[n]["label"], r["unread"] - before[n]) for n, r in self.results.items()
                     if r.get("ok") and n in before and r["unread"] > before[n]]
            if grown and self.config.get("notify"):
                total = sum(d for _, d in grown)
                self.notify(self.t("mail.new_mail", n=total) if total > 1 else self.t("mail.one_new_mail"),
                            ", ".join(f"{label} (+{d})" for label, d in grown))

    async def _one(self, account):
        try:
            folders = await asyncio.to_thread(fetch, account["host"], account["port"], account["user"], account["password"], account["folders"])
        except AuthFailed:
            self.blocked.add(account["n"])
            return {"ok": False, "error": "mail.refused", "auth": True}
        except Failure as e:
            return {"ok": False, "error": str(e)}
        except Exception as e:
            print(f"mail: account {account['n']}: {type(e).__name__}", flush=True)
            return {"ok": False, "error": "mail.cant_connect"}
        unread = sum(f["unread"] or 0 for f in folders)
        return {"ok": True, "error": None, "unread": unread, "folders": folders}

    def status(self):
        accounts = self._accounts()
        if not accounts:
            return self.t("mail.set_up_an_account")
        for n, a in accounts.items():
            if a["missing"]:
                return self.t("mail.account_problem", label=a["label"], problem=self.t(a["missing"]))
        for n, r in self.results.items():
            if r.get("auth"):
                return self.t("mail.refused_status", label=accounts[n]["label"])
        for n, r in self.results.items():
            if r.get("error"):
                return self.t("mail.account_problem", label=accounts[n]["label"], problem=self.t(r["error"]))
            bad = [f["name"] for f in r.get("folders") or [] if f["error"]]
            if bad:
                return self.t("mail.folders_not_found", label=accounts[n]["label"], folders=", ".join(bad))
        return self.error

    def _state(self):
        # Never the server, the user name or the password: only labels and counts.
        accounts = []
        for n, a in self._accounts().items():
            r = self.results.get(n) or {}
            accounts.append({
                "n": n, "label": a["label"], "ok": r.get("ok"), "unread": r.get("unread"),
                "error": self.t(r["error"]) if r.get("error") else None,
                "folders": [{"name": f["name"], "unread": f["unread"], "total": f["total"], "error": self.t(f["error"]) if f["error"] else None}
                            for f in r.get("folders") or []],
            })
        known = [a["unread"] for a in accounts if a["ok"]]
        unread = sum(known) if known else None
        return {"unread": unread, "has_unread": bool(unread), "accounts": accounts, "errors": sum(a["ok"] is False for a in accounts),
                "checked": self.checked}
