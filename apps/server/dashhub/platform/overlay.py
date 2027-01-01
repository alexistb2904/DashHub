import asyncio
import html
import json
import re
import secrets
import sys
import time
from collections import deque
from datetime import datetime, timedelta, timezone

from ..core import desktop_app, i18n

STAY = 24 * 3600
SPOTS = ["top-right", "top-left", "center", "bottom-right", "bottom-left"]
POWERSHELL = "{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\\WindowsPowerShell\\v1.0\\powershell.exe"

PAGE = """<!doctype html><meta charset="utf-8"><title>DashHub</title><style>
html{overflow:hidden;background:#141011}
body{margin:0;color:#d8d0cd;font:13px/1.4 "Segoe UI Variable Text","Segoe UI",system-ui,sans-serif}
body{display:flex;flex-direction:column;gap:3px;padding:14px 18px 16px;overflow-wrap:anywhere;animation:in 280ms cubic-bezier(.16,1,.3,1)}
header{display:flex;align-items:center;gap:7px;margin-bottom:5px;color:#a0978f;font-size:12px;font-weight:600}
b{font-size:15px;font-weight:600;white-space:pre-line}
p{margin:0;color:#a0978f;white-space:pre-line}
p:empty{display:none}
@keyframes in{from{opacity:0;transform:translateY(6px)}}
@media (prefers-reduced-motion:reduce){body{animation:none}}
</style><header><svg width="18" height="18" viewBox="0 0 320 320" aria-hidden="true"><rect x="8" y="8" width="304" height="304" rx="65" fill="#33363d"/>
<rect x="52" y="55" width="102" height="102" rx="26" fill="#d52b3e"/><rect x="166" y="55" width="102" height="102" rx="26" fill="#90939f"/>
<rect x="166" y="169" width="102" height="102" rx="26" fill="#f64f4d"/><rect x="52" y="169" width="102" height="102" rx="26" fill="#90939f"/></svg>DashHub</header>
<b>TITLE</b><p>BODY</p>BUTTONS
<script>addEventListener("load",()=>{document.title="h"+Math.ceil(document.body.getBoundingClientRect().height)})</script>"""


CHOICES = """<style>
nav{display:flex;gap:6px;margin-top:10px}
button{flex:1;min-height:32px;padding:6px 10px;border:0;border-radius:8px;background:#2a2426;color:#d8d0cd;font:inherit;font-weight:600;cursor:pointer}
button:first-child{background:#86393f;color:#fff}
button:hover{filter:brightness(1.15)}
button:focus-visible{outline:2px solid #d8d0cd;outline-offset:2px}
button:disabled{opacity:.5;cursor:default}
</style><nav>LIST</nav><script>document.querySelector("nav").addEventListener("click",e=>{const b=e.target.closest("button");if(!b)return;
document.querySelectorAll("nav button").forEach(x=>x.disabled=true);fetch("/overlay/answer?id="+encodeURIComponent(KEY)+"&button="+b.dataset.i,{method:"POST"})})</script>"""

MESSAGES = {}
ANSWERS = {}
TOASTS = {}
BUBBLES = {}
STAYING = []
OWN = deque(maxlen=20)  # clickable notifications: their sender tells the screens itself, so the mirror of the PC's notifications skips them
_listening = None


def page(key):
    title, body, buttons = MESSAGES.get(key, ("DashHub", "", []))
    choices = "".join(f'<button type="button" data-i="{i}">{html.escape(label)}</button>' for i, label in enumerate(buttons))
    parts = {"TITLE": html.escape(title), "BODY": html.escape(body),
             "BUTTONS": CHOICES.replace("LIST", choices).replace("KEY", json.dumps(key)) if buttons else ""}
    return re.sub("TITLE|BODY|BUTTONS", lambda m: parts[m.group()], PAGE)


def show(port, title, body, position, seconds, buttons=(), key=None):
    try:
        seconds = min(max(float(seconds), 1), STAY if buttons else 60)
    except (TypeError, ValueError):
        seconds = 5
    key = key or str(time.time_ns())
    # The text waits here for the window to ask for it: a long message does not fit in an address.
    MESSAGES[key] = (title or body, body if title else "", list(buttons))
    for old in list(MESSAGES)[:-8]:
        del MESSAGES[old]
    url = f"http://127.0.0.1:{port}/overlay?id={key}"
    event = {"event": "overlay", "url": url, "position": position if position in SPOTS else SPOTS[0], "seconds": seconds}
    if buttons:
        event["buttons"] = True
    desktop_app.tell(event)


def close():
    desktop_app.tell({"event": "overlay_close"})


def wait(on_answer, count, seconds):
    key = secrets.token_urlsafe(12)
    ANSWERS[key] = (on_answer, count)
    asyncio.get_running_loop().call_later(seconds, forget, key)
    return key


def forget(key):
    ANSWERS.pop(key, None)
    TOASTS.pop(key, None)
    for nid in [n for n, (k, _) in BUBBLES.items() if k == key]:
        del BUBBLES[nid]


def answered(key, index):
    on_answer, count = ANSWERS.get(key, (None, 0))
    if not 0 <= index < count:
        return False
    forget(key)
    on_answer(index)
    return True


def toast_xml(title, body, buttons=(), key="", tap=False, stay=False):
    if tap:
        return toast_xml(title, body).replace("<toast>", f'<toast launch="{html.escape(f"{key}:0")}">', 1)
    actions = "".join(f'<action content="{html.escape(label)}" arguments="{html.escape(f"{key}:{i}")}" activationType="background"/>'
                      for i, label in enumerate(buttons))
    opening = '<toast scenario="reminder">' if stay else "<toast>"
    return (f"{opening}<visual><binding template=\"ToastGeneric\"><text>{html.escape(title)}</text><text>{html.escape(body)}</text></binding></visual>"
            + (f"<actions>{actions}</actions>" if actions else "") + "</toast>")


def toast_clicked(loop, argument):
    key, _, index = str(argument).rpartition(":")
    if index.isdigit():
        loop.call_soon_threadsafe(answered, key, int(index))


def _toast(title, body, buttons=(), key="", seconds=0, loop=None, tap=False, stay=False):
    from winsdk.windows.data.xml.dom import XmlDocument
    from winsdk.windows.ui.notifications import ToastActivatedEventArgs, ToastNotification, ToastNotificationManager

    doc = XmlDocument()
    doc.load_xml(toast_xml(title, body, buttons, key, tap, stay))
    notification = ToastNotification(doc)
    if buttons:
        notification.expiration_time = datetime.now(timezone.utc) + timedelta(seconds=seconds)
        notification.add_activated(lambda _, args: toast_clicked(loop, ToastActivatedEventArgs._from(args).arguments))
        # The click handler lives as long as the notification object does.
        TOASTS[key] = notification
    # Windows only shows toasts from an app it knows: the installed DashHub, or PowerShell when run from the sources.
    app = "com.dashhub.desktop" if getattr(sys, "frozen", False) else POWERSHELL
    notifier = ToastNotificationManager.create_toast_notifier(app)
    notifier.show(notification)
    if stay:
        STAYING.append((notifier, notification))


def bubble_actions(buttons, tap=False):
    # "default" is the click on the notification itself.
    return [part for i, label in enumerate(buttons) for part in ("default" if tap else str(i), label)]


def bubble_signal(member, body):
    if member == "ActionInvoked" and len(body) == 2 and body[0] in BUBBLES:
        key, ids = BUBBLES[body[0]]
        if body[1] in ids:
            answered(key, ids.index(body[1]))


async def notify(title, body, buttons=(), on_answer=None, seconds=60, port=None, tap=None, stay=False):
    """`tap` says what a click on the notification itself does, and `on_answer` does it. `stay` keeps it on screen until it is answered."""
    if stay:
        seconds = STAY
    if tap:
        buttons = [tap]
        OWN.append((title, body))
    key = wait(on_answer, len(buttons), seconds) if buttons else ""
    if sys.platform == "win32":
        return await asyncio.to_thread(_toast, title, body, buttons, key, seconds, asyncio.get_running_loop(), bool(tap), stay)
    if sys.platform == "darwin" and buttons:
        if port is not None:
            return show(port, title, body, "top-right", 8 if tap else seconds, buttons, key)
        forget(key)
        if not tap:
            raise RuntimeError(i18n.t("core.needs_the_dashhub_app"))
    if sys.platform == "darwin":
        script = f"display notification {json.dumps(body, ensure_ascii=False)} with title {json.dumps(title, ensure_ascii=False)}"
        process = await asyncio.create_subprocess_exec("osascript", "-e", script)
        await process.wait()
        return
    from .linux import dbus

    global _listening
    if buttons and _listening is not (connection := await dbus.bus()):
        await dbus.on_signal("type='signal',interface='org.freedesktop.Notifications',member='ActionInvoked'", bubble_signal)
        _listening = connection
    hints, expires = {}, int(seconds * 1000) if buttons and not tap else -1
    if stay:
        from dbus_fast import Variant

        # Critical, or GNOME takes it off the screen after a few seconds.
        hints, expires = {"urgency": Variant("y", 2)}, 0
    reply = await dbus.call("org.freedesktop.Notifications", "/org/freedesktop/Notifications", "org.freedesktop.Notifications", "Notify",
                            "susssasa{sv}i", ["DashHub", 0, "", title, body, actions := bubble_actions(buttons, bool(tap)), hints, expires])
    if buttons:
        BUBBLES[reply[0]] = key, actions[::2]
    if stay:
        STAYING.append(reply[0])


async def withdraw():
    """The buttons of a notification only work while this server runs."""
    gone, STAYING[:] = list(STAYING), []
    for item in gone:
        try:
            if sys.platform == "win32":
                notifier, notification = item
                await asyncio.to_thread(notifier.hide, notification)
            else:
                from .linux import dbus

                await dbus.call("org.freedesktop.Notifications", "/org/freedesktop/Notifications", "org.freedesktop.Notifications", "CloseNotification", "u", [item])
        except Exception as e:
            print(f"Notification left on screen: {e!r}", flush=True)
