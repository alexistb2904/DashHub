import asyncio
import importlib.util
import os
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "apps" / "server"))
os.environ.setdefault("DASHHUB_DATA", tempfile.mkdtemp())

spec = importlib.util.spec_from_file_location("notifications_plugin", HERE / "plugin.py", submodule_search_locations=[str(HERE)])
mod = importlib.util.module_from_spec(spec)
sys.modules["notifications_plugin"] = mod
spec.loader.exec_module(mod)
mac_spec = importlib.util.spec_from_file_location("notifications_plugin.macos", HERE / "macos.py")
mac = importlib.util.module_from_spec(mac_spec)
mac_spec.loader.exec_module(mac)


def mac_database(folder):
    import plistlib
    import sqlite3

    db = Path(folder) / "db"
    con = sqlite3.connect(db)
    con.executescript("CREATE TABLE app (app_id INTEGER PRIMARY KEY, identifier TEXT);"
                      "CREATE TABLE record (rec_id INTEGER PRIMARY KEY, app_id INTEGER, data BLOB, delivered_date REAL);")
    con.execute("INSERT INTO app VALUES (1, 'com.apple.mail'), (2, 'com.tinyspeck.slackmacgap')")
    rows = [(1, 1, {"app": "com.apple.mail", "req": {"titl": "Léa", "subt": "Lunch", "body": "Tomorrow  at noon?"}}, 700000000.0),
            (2, 2, {"app": "com.tinyspeck.slackmacgap", "req": {"titl": "", "body": ""}}, 700000001.0),
            (3, 2, {"req": {"body": "Deploy done"}}, 700000002.0)]
    for rec, app, data, when in rows:
        con.execute("INSERT INTO record VALUES (?, ?, ?, ?)", (rec, app, plistlib.dumps(data, fmt=plistlib.FMT_BINARY), when))
    con.execute("INSERT INTO record VALUES (4, 1, ?, 700000003.0)", (b"broken",))
    con.commit()
    con.close()
    return db


with tempfile.TemporaryDirectory() as folder:
    db = mac_database(folder)
    found, last = mac.records(db)
    assert [n["rec"] for n in found] == [1, 3] and last == 4
    assert found[0] == {"rec": 1, "bundle": "com.apple.mail", "title": "Léa", "body": "Lunch Tomorrow at noon?", "time": 700000000.0 + mac.MAC_EPOCH}
    assert found[1]["bundle"] == "com.tinyspeck.slackmacgap" and found[1]["title"] == ""
    assert mac.records(db, after=1, limit=1) == ([], 2) and mac.records(db, after=2, limit=1)[0][0]["rec"] == 3 and mac.last_id(db) == 4
    assert mac.stamp(db) and mac.stamp(Path(folder) / "none") is None
    try:
        mac.records(Path(folder) / "none")
    except PermissionError:
        pass
    else:
        raise AssertionError("a missing database was read")
    home = Path(folder) / "home"
    assert mac.store(home) in (None, mac.store(Path(folder) / "elsewhere"))
    target = home / "Library" / "Group Containers" / "group.com.apple.usernoted" / "db2" / "db"
    target.parent.mkdir(parents=True)
    target.write_bytes(b"")
    assert mac.store(home) == target

for app_id in ("Microsoft.WindowsTerminal_8wekyb3d8bbwe!App", "com.squirrel.Discord.Discord", r"{6D809377-6AF0-444B}\app\x.exe"):
    assert mod.APP_ID.fullmatch(app_id), app_id
for app_id in ("a,/select", 'a"b', "", "x" * 301):
    assert not mod.APP_ID.fullmatch(app_id), app_id


class FakeHost:
    def __init__(self):
        self.data = Path(os.environ["DASHHUB_DATA"])
        self.state, self.taps, self.sent = {}, {}, []
        self.notify_sink = None

    def publish(self, key, value):
        self.sent.append((key, value))

    def set_state(self, key, value):
        self.state[key] = value

    def tap(self, item, actions):
        self.taps[str(item["id"])] = actions
        item["tap"] = True


async def mac_notifications():
    import plistlib
    import sqlite3

    mod.mac = mac
    names = {"com.apple.mail": "Mail"}
    with tempfile.TemporaryDirectory() as folder:
        db = mac_database(folder)
        with mock.patch.object(mac, "store", return_value=db), mock.patch.object(mac, "app_name", side_effect=lambda b: names.get(b, b)):
            host = FakeHost()
            p = mod.Notifications(host, HERE)
            await p.start()
            assert (await p._poll_mac())["list"] == [] and p.mac_after is None
            p.config["mac_system"] = True
            state = await p._poll_mac()
            assert [(n["app"], n["title"]) for n in state["list"]] == [("Mail", "Léa"), ("com.tinyspeck.slackmacgap", "com.tinyspeck.slackmacgap")]
            assert not host.sent and p.mac_after == 4 and p.status() is None
            con = sqlite3.connect(db)
            con.execute("INSERT INTO record VALUES (5, 1, ?, 700000010.0)", (plistlib.dumps({"req": {"titl": "New mail"}}, fmt=plistlib.FMT_BINARY),))
            con.commit()
            con.close()
            p.read_at -= mod.RECHECK
            p.config["open_app"] = True
            await p._poll_mac()
            assert host.sent[-1][0] == "notify" and host.sent[-1][1]["title"] == "New mail" and p.mac_after == 5
            assert host.taps == {"m5": [{"do": "notifications.open_app", "id": "m5"}]}
            with mock.patch.object(mod.subprocess, "Popen") as popen, mock.patch.object(mod.sys, "platform", "darwin"):
                p.open_app("m5")
                assert popen.call_args.args[0] == ["/usr/bin/open", "-b", "com.apple.mail"]
        with mock.patch.object(mac, "store", return_value=None):
            p.mac_after = None
            await p._poll_mac()
            assert p.status() == p.t("notifications.mac_needs_full_disk_access")
        p.config["mac_system"] = False
        await p._poll_mac()
        assert p.status() is None
        await p.stop()


async def main():
    await mac_notifications()
    host = FakeHost()
    p = mod.Notifications(host, HERE)
    await p.start()
    p.app_ids["7"] = "com.squirrel.Discord.Discord"
    p._arrive({"id": 7, "app": "Discord", "title": "Hi", "body": "", "time": 1})
    assert "7" not in host.taps
    p.config["open_app"] = True
    p._arrive({"id": 7, "app": "Discord", "title": "Hi", "body": "", "time": 2})
    p._arrive({"id": 8, "app": "Other", "title": "No id", "body": "", "time": 3})
    assert host.taps == {"7": [{"do": "notifications.open_app", "id": "7"}]} and p.history[-2]["tap"]
    with mock.patch.object(mod.subprocess, "Popen") as popen, mock.patch.object(mod.sys, "platform", "win32"):
        p.open_app("7")
        p.open_app("8")
        p.app_ids["9"] = "a,/select"
        p.open_app("9")
        assert popen.call_args_list == [mock.call(["explorer.exe", "shell:AppsFolder\com.squirrel.Discord.Discord"])]
    await p.stop()

    win = mod.Notifications(FakeHost(), HERE)
    await win.start()
    reads, stamp = [], ["a"]

    async def toasts(kind):
        reads.append(kind)
        return [SimpleNamespace(id=n) for n in range(len(reads))]

    listener = SimpleNamespace(request_access_async=mock.AsyncMock(), get_notifications_async=toasts)
    item = lambda n: {"id": n.id, "app": "App", "title": str(n.id), "body": "", "time": n.id}
    with mock.patch.object(mod.sys, "platform", "win32"), mock.patch.object(mod, "_stamp", lambda: stamp[0]), \
            mock.patch.dict(sys.modules, {
                "winsdk.windows.ui.notifications": SimpleNamespace(NotificationKinds=SimpleNamespace(TOAST=1)),
                "winsdk.windows.ui.notifications.management": SimpleNamespace(UserNotificationListener=SimpleNamespace(current=listener)),
            }), mock.patch.object(win, "_read", item):
        await win.poll()
        await win.poll()
        assert len(reads) == 1
        stamp[0] = "b"
        state = await win.poll()
        assert len(reads) == 2 and state["list"][-1]["id"] == 1
        win.read_at -= mod.RECHECK
        await win.poll()
        assert len(reads) == 3
        stamp[0] = None
        await win.poll()
        await win.poll()
        assert len(reads) == 5

    mac_host = FakeHost()
    mac = mod.Notifications(mac_host, HERE)
    with mock.patch.object(mod.sys, "platform", "darwin"), mock.patch.object(mac, "_poll_dbus", new_callable=mock.AsyncMock) as dbus_poll:
        await mac.start()
        assert mac_host.notify_sink is not None
        mac_host.notify_sink({"id": "mac-1", "app": "Agent", "title": "Ready", "body": "", "time": 4})
        state = await mac.poll()
        assert state["list"][-1]["id"] == "mac-1"
        assert ("notify", state["list"][-1]) in mac_host.sent
        dbus_poll.assert_not_awaited()
        await mac.stop()
        assert mac_host.notify_sink is None


def check_deck():
    plugin = mod.Notifications(__import__("types").SimpleNamespace(state={"notifications": {"list": [{"id": n, "title": "x"} for n in range(5)]}}, settings={"port": 1}), HERE)
    deck = plugin.stream_deck({}, 2, 1)
    assert deck["more"] and len(deck["faces"]) == 5

check_deck()
asyncio.run(main())
print("notifications: ok")
