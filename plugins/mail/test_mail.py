import asyncio
import imaplib
import importlib.util
import os
import socket
import ssl
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "apps" / "server"))
os.environ["DASHHUB_DATA"] = tempfile.mkdtemp()
spec = importlib.util.spec_from_file_location("mail_plugin", HERE / "plugin.py")
mail = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mail)

TIME = [500.0]
mail.clock = lambda: TIME[0]

PASSWORD = "app-pass-1234"
# What each (host, user, password) may see: folder name as sent on the wire -> (messages, unseen).
SERVERS = {
    ("imap.gmail.com", 993): {"user": "me@gmail.com", "password": PASSWORD,
                              "folders": {"INBOX": (120, 3), "Bo&AO4-te de r&AOk-ception": (8, 2), "[Gmail]/Spam": (40, 40)}},
    ("imap.example.com", 143): {"user": "work@example.com", "password": "pässwörd", "starttls": True,
                                "folders": {"INBOX": (10, 5), "R&-D": (3, 1)}},
    ("old.example.com", 143): {"user": "a", "password": "b", "starttls": False, "folders": {"INBOX": (1, 1)}},
    ("imap.mail.me.com", 993): {"user": "me@icloud.com", "password": "right", "folders": {"INBOX": (2, 0)}},
}
ALLOWED = {"login", "authenticate", "status", "logout", "starttls", "shutdown"}


class FakeIMAP:
    opened, calls = [], []

    def __init__(self, host, port, ssl_context=None, timeout=None):
        if host == "nowhere.example":
            raise socket.gaierror("no such host")
        if host == "selfsigned.example":
            raise ssl.SSLCertVerificationError("certificate verify failed")
        self.key = (host, port)
        self.server = SERVERS[self.key]
        self.tls = isinstance(self, FakeSSL)
        self.authed = False
        if self.tls:
            assert isinstance(ssl_context, ssl.SSLContext) and ssl_context.verify_mode == ssl.CERT_REQUIRED and ssl_context.check_hostname
        assert timeout, "every connection has a time limit"
        FakeIMAP.opened.append(self.key)

    def __getattribute__(self, name):
        if not name.startswith("_") and name not in ("key", "server", "tls", "authed", "opened", "calls"):
            if name not in ALLOWED:
                raise AssertionError(f"the plugin must never call {name}")
            FakeIMAP.calls.append((object.__getattribute__(self, "key"), name))
        return object.__getattribute__(self, name)

    def starttls(self, ssl_context=None):
        if not self.server.get("starttls"):
            raise imaplib.IMAP4.error("STARTTLS extension not supported by server.")
        assert ssl_context.verify_mode == ssl.CERT_REQUIRED and ssl_context.check_hostname
        self.tls = True

    def shutdown(self):
        pass

    def _check(self, user, password):
        assert self.tls, "the password only travels encrypted"
        if (user, password) != (self.server["user"], self.server["password"]):
            raise imaplib.IMAP4.error("[AUTHENTICATIONFAILED] Invalid credentials (Failure)")
        self.authed = True

    def login(self, user, password):
        self._check(user, password)
        return "OK", [b"LOGIN completed"]

    def authenticate(self, mechanism, authobject):
        assert mechanism == "PLAIN"
        _, user, password = authobject(b"").decode().split("\0")
        self._check(user, password)
        return "OK", [b"AUTHENTICATE completed"]

    def status(self, mailbox, names):
        assert self.authed and names == "(MESSAGES UNSEEN)"
        assert mailbox.startswith('"') and mailbox.endswith('"'), mailbox
        name = mailbox[1:-1].replace('\\"', '"').replace("\\\\", "\\")
        if name not in self.server["folders"]:
            return "NO", [b"[NONEXISTENT] Unknown Mailbox"]
        messages, unseen = self.server["folders"][name]
        if name == "INBOX" and self.key[0] == "imap.example.com":
            return "OK", [(b'* STATUS {5}', b"INBOX"), f" (MESSAGES {messages} UNSEEN {unseen})".encode()]
        return "OK", [f'{mailbox} (MESSAGES {messages} UNSEEN {unseen})'.encode()]

    def logout(self):
        return "BYE", [b""]


class FakeSSL(FakeIMAP):
    pass


mail.IMAP4, mail.IMAP4_SSL = FakeIMAP, FakeSSL


class Host:
    def __init__(self):
        self.state, self.data, self.http, self.notes = {}, Path(os.environ["DASHHUB_DATA"]), None, []

    def set_state(self, key, value):
        self.state[key] = value

    def kick(self, *_):
        pass

    def notify(self, app, title, body, sticky, **extra):
        self.notes.append((title, body))


def check_helpers():
    assert mail.utf7("INBOX") == "INBOX" and mail.utf7("R&D") == "R&-D" and mail.utf7("Tom & Jerry") == "Tom &- Jerry"
    assert mail.utf7("Boîte de réception") == "Bo&AO4-te de r&AOk-ception"
    assert mail.utf7("~peter/mail/台北/日本語") == "~peter/mail/&U,BTFw-/&ZeVnLIqe-"  # RFC 3501 example
    assert mail.utf7("Bo&AO4-te") == "Bo&AO4-te", "an already encoded name is left alone"
    assert mail.quoted('Say "hi"\\') == '"Say \\"hi\\"\\\\"'
    for bad in ("a\r\nA1 DELETE INBOX", "x\0"):
        try:
            mail.quoted(bad)
            raise AssertionError("a folder name with a line break must be refused")
        except ValueError:
            pass
    assert mail.counts([b'"INBOX" (MESSAGES 12 UNSEEN 3)']) == {"MESSAGES": 12, "UNSEEN": 3}
    assert mail.counts([b"INBOX (UNSEEN 0 MESSAGES 4)"]) == {"MESSAGES": 4, "UNSEEN": 0}
    assert mail.counts([b'"Bo&AO4-te (old)" (UNSEEN 7)']) == {"UNSEEN": 7}
    assert mail.counts([(b"* STATUS {5}", b"INBOX"), b" (MESSAGES 1 UNSEEN 1)"]) == {"MESSAGES": 1, "UNSEEN": 1}
    for garbage in ([b"nonsense"], [None], []):
        try:
            mail.counts(garbage)
            raise AssertionError(garbage)
        except ValueError:
            pass
    assert mail.server("imap.example.com") == ("imap.example.com", 993)
    assert mail.server("imap.example.com:143") == ("imap.example.com", 143)
    assert mail.server("imaps://mail.example.org:1993/") == ("mail.example.org", 1993)


async def main():
    check_helpers()
    host = Host()
    plugin = mail.Mail(host, HERE)
    plugin.config = {}
    await plugin.start()
    assert "choose a mail service" in plugin.status().lower()
    assert host.state["mail"]["accounts"] == [] and host.state["mail"]["unread"] is None

    plugin.config = {
        "account1_provider": "gmail", "account1_user": "me@gmail.com", "account1_password": PASSWORD,
        "account1_folders": ["INBOX", "Boîte de réception", "Archive"],
        "account2": True, "account2_provider": "other", "account2_host": "imap.example.com:143", "account2_user": "work@example.com",
        "account2_password": "pässwörd", "account2_folders": ["INBOX", "R&D"], "account2_label": "Work",
        "account3": True, "account3_provider": "icloud", "account3_user": "me@icloud.com", "account3_password": "wrong",
    }
    await plugin.configure()
    state = await plugin.poll()
    accounts = {a["n"]: a for a in state["accounts"]}
    assert accounts[1]["label"] == "Gmail" and accounts[1]["ok"] is True and accounts[1]["unread"] == 5
    assert [(f["name"], f["unread"], f["total"]) for f in accounts[1]["folders"]] == [
        ("INBOX", 3, 120), ("Boîte de réception", 2, 8), ("Archive", None, None)]
    assert accounts[1]["folders"][2]["error"] == "folder not found"
    assert accounts[2]["label"] == "Work" and accounts[2]["unread"] == 6, accounts[2]
    assert accounts[3]["label"] == "iCloud Mail" and accounts[3]["ok"] is False and accounts[3]["error"] == "user name or password refused"
    assert state["unread"] == 11 and state["has_unread"] is True and state["errors"] == 1
    assert "refused" in plugin.status() and "iCloud" in plugin.status()
    private = repr(state)
    for secret in ("gmail.com", "example.com", "icloud.com", PASSWORD, "pässwörd", "wrong", "imap."):
        assert secret not in private, secret
    assert {name for _, name in FakeIMAP.calls} <= ALLOWED
    assert ((("imap.example.com", 143), "authenticate")) in FakeIMAP.calls, "a non-ASCII password goes through AUTHENTICATE PLAIN"
    assert ((("imap.example.com", 143), "starttls")) in FakeIMAP.calls

    built, build = [], ssl.create_default_context
    ssl.create_default_context = lambda: built.append(1) or build()
    opened = len(FakeIMAP.opened)
    TIME[0] += 30
    assert await plugin.poll() is None and len(FakeIMAP.opened) == opened, "no new connection before the interval"
    TIME[0] += 91
    state = await plugin.poll()
    assert len(FakeIMAP.opened) == opened + 2 and ("imap.mail.me.com", 993) not in FakeIMAP.opened[opened:], \
        "an account whose password was refused isn't tried again"
    await plugin.check()
    assert ("imap.mail.me.com", 993) not in FakeIMAP.opened[opened:], "not even with Check now"
    plugin.config["account3_password"] = "right"
    await plugin.configure()
    state = await plugin.poll()
    assert {a["n"]: a for a in state["accounts"]}[3]["ok"] is True and state["unread"] == 11 and state["errors"] == 0

    plugin.config["notify"] = True
    assert plugin.wanted() is True
    SERVERS[("imap.gmail.com", 993)]["folders"]["INBOX"] = (122, 5)
    SERVERS[("imap.example.com", 143)]["folders"]["R&-D"] = (4, 2)
    await plugin.check()
    assert host.state["mail"]["unread"] == 14
    assert host.notes == [("3 new emails", "Gmail (+2), Work (+1)")], host.notes
    SERVERS[("imap.gmail.com", 993)]["folders"]["INBOX"] = (122, 1)
    await plugin.check()
    assert len(host.notes) == 1, "reading mail elsewhere is not news"

    plugin.config = {"account1_provider": "other", "account1_host": "old.example.com:143", "account1_user": "a", "account1_password": "b",
                     "account2": True, "account2_provider": "other", "account2_host": "nowhere.example", "account2_user": "x",
                     "account2_password": "y", "account3": True, "account3_provider": "other", "account3_host": "selfsigned.example",
                     "account3_user": "x", "account3_password": "y"}
    FakeIMAP.calls.clear()
    assert not built, "every check shares one TLS context"
    await plugin.configure()
    state = await plugin.poll()
    await plugin.check()
    assert built, "after a refused certificate, the next check reads the trusted ones again"
    errors = {a["n"]: a["error"] for a in state["accounts"]}
    assert "STARTTLS" in errors[1] and errors[2] == "server not found" and errors[3] == "the server's certificate isn't valid", errors
    assert not any(name in ("login", "authenticate") for _, name in FakeIMAP.calls), "no password without TLS"
    assert state["unread"] is None and "STARTTLS" in plugin.status()

    plugin.config = {"account1_provider": "fastmail", "account1_user": "me@fastmail.com"}
    await plugin.configure()
    assert plugin.status() == "Fastmail: enter the password."
    plugin.config = {"account1_provider": "other", "account1_user": "me", "account1_password": "pw"}
    await plugin.configure()
    assert plugin.status() == "Account 1: enter the IMAP server."
    await plugin.stop()


asyncio.run(main())
print("mail: ok")
