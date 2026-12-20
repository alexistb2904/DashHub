"""The Mac's notifications, read from Notification Center's own database. macOS lets a process read it only with Full Disk Access."""
import os
import plistlib
import sqlite3
from pathlib import Path

MAC_EPOCH = 978307200
DARWIN_USER_DIR = 65537
BATCH = 100
QUERY = ("SELECT r.rec_id, a.identifier, r.data, r.delivered_date FROM record r LEFT JOIN app a ON a.app_id = r.app_id "
         "WHERE r.rec_id > ? ORDER BY r.rec_id LIMIT ?")


def store(home=None):
    paths = [Path(home or Path.home()) / "Library" / "Group Containers" / "group.com.apple.usernoted" / "db2" / "db"]
    try:
        paths.append(Path(os.confstr(DARWIN_USER_DIR)) / "com.apple.notificationcenter" / "db2" / "db")
    except (ValueError, OSError, TypeError, AttributeError):
        pass
    return next((p for p in paths if p.exists()), None)


def stamp(db):
    marks = []
    for path in (Path(db), Path(f"{db}-wal")):
        try:
            info = path.stat()
            marks.append((info.st_mtime_ns, info.st_size))
        except OSError:
            marks.append(None)
    return tuple(marks) if marks[0] else None


def entry(rec_id, bundle, data, delivered):
    try:
        info = plistlib.loads(data) if data else {}
    except (plistlib.InvalidFileException, ValueError, TypeError, OverflowError):
        return None
    request = info.get("req") if isinstance(info, dict) else None
    if not isinstance(request, dict):
        return None
    title = str(request.get("titl") or "").strip()
    subtitle = str(request.get("subt") or "").strip()
    body = " ".join(str(request.get("body") or "").split())
    if not title and not body:
        return None
    when = delivered if isinstance(delivered, (int, float)) else info.get("date")
    return {"rec": int(rec_id), "bundle": str(bundle or info.get("app") or ""), "title": title,
            "body": " ".join(t for t in (subtitle, body) if t), "time": float(when) + MAC_EPOCH if isinstance(when, (int, float)) else 0.0}


def records(db, after=0, limit=BATCH):
    """(notifications newer than rec_id `after`, the last rec_id read). PermissionError when macOS keeps the database closed."""
    try:
        con = sqlite3.connect(f"file:{Path(db).as_posix()}?mode=ro", uri=True, timeout=1)
    except sqlite3.Error as e:
        raise PermissionError(str(e)) from None
    try:
        rows = con.execute(QUERY, (int(after), int(limit))).fetchall()
    except sqlite3.DatabaseError as e:
        raise PermissionError(str(e)) from None
    finally:
        con.close()
    return [item for item in (entry(*row) for row in rows) if item], max((int(row[0]) for row in rows), default=int(after))


def last_id(db):
    try:
        con = sqlite3.connect(f"file:{Path(db).as_posix()}?mode=ro", uri=True, timeout=1)
    except sqlite3.Error as e:
        raise PermissionError(str(e)) from None
    try:
        return int(con.execute("SELECT COALESCE(MAX(rec_id), 0) FROM record").fetchone()[0])
    except sqlite3.DatabaseError as e:
        raise PermissionError(str(e)) from None
    finally:
        con.close()


_names = {}


def app_name(bundle):
    if bundle not in _names:
        name = ""
        try:
            import objc
            from AppKit import NSFileManager, NSWorkspace

            with objc.autorelease_pool():
                url = NSWorkspace.sharedWorkspace().URLForApplicationWithBundleIdentifier_(bundle)
                if url is not None:
                    name = str(NSFileManager.defaultManager().displayNameAtPath_(url.path()) or "").removesuffix(".app")
        except Exception:
            name = ""
        _names[bundle] = name or bundle.rsplit(".", 1)[-1] or "macOS"
    return _names[bundle]
