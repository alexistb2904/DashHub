import asyncio
import html
import os
import re
import subprocess
import sys
import time
from collections import OrderedDict

from dashhub.stream_deck import keyart
from dashhub.platform import overlay
from dashhub.api import Plugin, action, field

if sys.platform == "win32":
    STORE = [os.path.join(os.environ.get("LOCALAPPDATA", ""), "Microsoft", "Windows", "Notifications", name)
             for name in ("wpndatabase.db", "wpndatabase.db-wal")]
else:
    from dashhub.platform.linux import dbus

    if sys.platform == "darwin":
        from . import macos as mac

    RULE = "type='method_call',interface='org.freedesktop.Notifications',member='Notify'"
    TAGS = re.compile(r"<[^>]+>")


APP_ID = re.compile(r"[\w.!{}\\ :-]{1,300}")
BUNDLE_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9.-]{0,200}")
RECHECK = 60
OPENS = ("win32", "darwin")


def _stamp():
    marks = []
    for path in STORE:
        try:
            info = os.stat(path)
            marks.append((info.st_mtime_ns, info.st_size))
        except OSError:
            marks.append(None)
    return tuple(marks) if marks[0] else None


class Notifications(Plugin):
    id = "notifications"
    name = "notifications.notifications"
    icon = "bell"
    description = ("notifications.mac_extension_only" if sys.platform == "darwin"
                   else "notifications.shows_windows_and_extension_notifications_as")
    interval = 1 if sys.platform == "win32" else 2
    always = True
    settings = [
        field("banner", "notifications.show_a_banner_when_one_arrives", kind="bool", default=True, quick=True),
        field("seconds", "notifications.banner_duration_in_seconds", kind="number", default=6, quick=True),
        *([field("mac_system", "notifications.show_the_macs_notifications", kind="bool", default=False, quick=True,
                 help="notifications.mac_full_disk_access_help")] if sys.platform == "darwin" else []),
        *([field("open_app", "notifications.tap_opens_the_app_on_the_pc", kind="bool", default=False,
                 help="notifications.tap_opens_the_app_hint")] if sys.platform in OPENS else []),
        field("mode", "notifications.apps_text", kind="select", default="all", quick=True,
              choices=[["all", "notifications.all"], ["only", "notifications.only_those_in_the_list"], ["except", "notifications.all_except_those_in_the_list"]]),
        field("apps", "notifications.app_list", kind="list", default=[], source="notifications.apps", quick=True),
    ]
    widgets = [dict(type="notifications.list", may=["notifications.dismiss"], label="notifications.notifications", icon="bell", w=6, h=4, fields=[])]
    stream_deck_support = {"notifications.list": "keys"}

    async def start(self):
        self.seen = None
        self.stamp, self.read_at = None, 0.0
        self.history = []
        self.apps = set()
        self.monitor = None
        self.count = 0
        self.app_ids = OrderedDict()
        self.mac_after, self.mac_denied = None, False
        self.host.notify_sink = self.push

    async def stop(self):
        self.host.notify_sink = None
        if self.monitor is not None:
            self.monitor.disconnect()
            self.monitor = None

    async def configure(self):
        self.publish(self._state())

    def status(self):
        if self.mac_denied:
            return self.t("notifications.mac_needs_full_disk_access")
        return self.error

    def _allowed(self, item):
        mode, apps = self.config.get("mode", "all"), self.config.get("apps") or []
        return mode == "all" or (item["app"] in apps) == (mode == "only")

    def _state(self):
        return {"list": [n for n in self.history if self._allowed(n)][-15:], "apps": sorted(self.apps),
                "seconds": self.config.get("seconds", 6)}

    def _arrive(self, item):
        if (item["title"], item["body"]) in overlay.OWN:
            return
        if self.config.get("open_app") and self.app_ids.get(str(item["id"])):
            self.host.tap(item, [{"do": "notifications.open_app", "id": str(item["id"])}])
        self.apps.add(item["app"])
        self.history = (self.history + [item])[-40:]
        if self._allowed(item) and self.config.get("banner", True):
            self.host.publish("notify", item)

    def push(self, item):
        self._arrive(item)
        self.publish(self._state())

    @action("dismiss", "notifications.dismiss_a_notification", hidden=True, fields=[field("id", "notifications.notification")])
    def dismiss(self, id=""):
        self.history = [n for n in self.history if str(n["id"]) != str(id)]
        self.publish(self._state())

    @action("open_app", "notifications.open_its_app_on_the_pc", hidden=True, fields=[field("id", "notifications.notification")])
    def open_app(self, id=""):
        app_id = self.app_ids.get(str(id))
        if not self.config.get("open_app") or not app_id:
            return
        if sys.platform == "win32" and APP_ID.fullmatch(app_id):
            subprocess.Popen(["explorer.exe", f"shell:AppsFolder\\{app_id}"])
        elif sys.platform == "darwin" and BUNDLE_ID.fullmatch(app_id):
            subprocess.Popen(["/usr/bin/open", "-b", app_id], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def stream_deck(self, w, wide, high):
        items = list(reversed((self.host.state.get("notifications") or {}).get("list") or []))[:60]
        return {"faces": [{"t": "words", "text": n.get("title") or n.get("body") or "", "top": n.get("app") or "",
                           "do": [{"do": "notifications.dismiss", "id": str(n["id"])}]} for n in items], "more": True} if items else keyart.away("bell")

    async def poll(self):
        if sys.platform == "darwin":
            return await self._poll_mac()
        if sys.platform != "win32":
            return await self._poll_dbus()
        # Reading the action center costs about 1 ms of CPU per toast, while Windows writes its store on disk when one arrives.
        stamp, now = _stamp(), time.monotonic()
        if self.seen is not None and stamp is not None and stamp == self.stamp and now - self.read_at < RECHECK:
            return self._state()
        from winsdk.windows.ui.notifications import NotificationKinds
        from winsdk.windows.ui.notifications.management import UserNotificationListener

        listener = UserNotificationListener.current
        if self.seen is None:
            await listener.request_access_async()
        toasts = {n.id: n for n in await listener.get_notifications_async(NotificationKinds.TOAST)}
        if self.seen is None:
            items = [self._read(n) for n in toasts.values()]
            items.sort(key=lambda i: i["time"])
            self.apps.update(i["app"] for i in items)
            self.history = sorted(items + self.history, key=lambda item: item["time"])[-40:]
        else:
            for item in sorted((self._read(n) for i, n in toasts.items() if i not in self.seen), key=lambda i: i["time"]):
                self._arrive(item)
        self.seen = set(toasts)
        self.stamp, self.read_at = stamp, now
        while len(self.app_ids) > 200:
            self.app_ids.popitem(last=False)
        return self._state()

    def _read(self, n):
        from winsdk.windows.ui.notifications import KnownNotificationBindings

        try:
            info = n.app_info
            app = info.display_info.display_name
        except Exception:
            info, app = None, "Windows"
        binding = n.notification.visual.get_binding(KnownNotificationBindings.toast_generic)
        texts = [t.text.strip() for t in binding.get_text_elements() if t.text and t.text.strip()] if binding else []
        try:
            self.app_ids[str(n.id)] = info.app_user_model_id
        except Exception:
            pass
        return {"id": n.id, "app": app, "title": texts[0] if texts else app,
                "body": " ".join(texts[1:]), "time": n.creation_time.timestamp()}

    async def _poll_mac(self):
        if not self.config.get("mac_system"):
            self.mac_after, self.mac_denied = None, False
            return self._state()
        try:
            first, items = await asyncio.to_thread(self._read_mac)
            self.mac_denied = False
        except (PermissionError, OSError):
            self.mac_denied, first, items = True, False, []
        for item in items:
            self.app_ids[str(item["id"])] = item.pop("bundle")
            if first:
                self.apps.add(item["app"])
                self.history = (self.history + [item])[-40:]
            else:
                self._arrive(item)
        while len(self.app_ids) > 200:
            self.app_ids.popitem(last=False)
        return self._state()

    def _read_mac(self):
        db = mac.store()
        if db is None:
            raise PermissionError("no notification database")
        mark, now = mac.stamp(db), time.monotonic()
        if self.mac_after is not None and mark is not None and mark == self.stamp and now - self.read_at < RECHECK:
            return False, []
        first = self.mac_after is None
        if first:
            self.mac_after = max(0, mac.last_id(db) - 15)
        found, self.mac_after = mac.records(db, self.mac_after)
        self.stamp, self.read_at = mark, now
        return first, [{"id": f"m{n['rec']}", "app": mac.app_name(n["bundle"]), "bundle": n["bundle"], "title": n["title"] or mac.app_name(n["bundle"]),
                        "body": n["body"], "time": n["time"]} for n in found]

    async def _poll_dbus(self):
        if self.monitor is None or not self.monitor.connected:
            self.monitor = await dbus.monitor([RULE], self._on_dbus)
        return self._state()

    def _on_dbus(self, member, body):
        if member != "Notify" or len(body) < 7:
            return
        app, _, _, summary, text, _, hints = body[:7]
        app = app or (hints or {}).get("desktop-entry") or "Linux"
        summary = html.unescape(TAGS.sub("", summary or "")).strip()
        text = " ".join(html.unescape(TAGS.sub("", text or "")).split())
        if not summary and not text:
            return
        self.count += 1
        self._arrive({"id": f"n{self.count}-{time.time():.3f}", "app": app, "title": summary or app, "body": text, "time": time.time()})
        self.publish(self._state())
