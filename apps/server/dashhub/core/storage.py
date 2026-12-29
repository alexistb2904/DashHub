import asyncio
import json
import sqlite3
import time
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

LIMIT = 10 * 1024 * 1024
KV = "dashhub_kv"
PRAGMAS = {"user_version", "foreign_keys", "foreign_key_list", "table_info", "table_xinfo", "table_list", "index_list", "index_info"}


def _authorize(action, arg1, arg2, db, source):
    if action in (sqlite3.SQLITE_ATTACH, sqlite3.SQLITE_DETACH):
        return sqlite3.SQLITE_DENY
    if action == sqlite3.SQLITE_PRAGMA and arg1.lower() not in PRAGMAS:
        return sqlite3.SQLITE_DENY
    return sqlite3.SQLITE_OK


def _connect(path):
    path.touch(mode=0o600)  # it may hold sign-ins
    path.chmod(0o600)
    db = sqlite3.connect(path, isolation_level=None)
    try:
        db.execute("PRAGMA journal_mode=WAL")
        db.execute(f"PRAGMA max_page_count={LIMIT // db.execute('PRAGMA page_size').fetchone()[0]}")
        db.execute(f"CREATE TABLE IF NOT EXISTS {KV} (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
    except sqlite3.DatabaseError:
        db.close()
        raise
    db.row_factory = sqlite3.Row
    db.set_authorizer(_authorize)
    return db


class Storage:
    def __init__(self, path, peer):
        self.path = path
        self._peer = peer
        self._pool = ThreadPoolExecutor(1, thread_name_prefix=f"storage-{path.stem}")
        self._db = None

    # everything below that touches self._db runs on the store's own thread, one call at a time
    def _open(self):
        if self._db is None:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            try:
                self._db = _connect(self.path)
            except sqlite3.DatabaseError as error:
                # a full disk or a locked file says nothing about the data
                if error.sqlite_errorcode & 0xFF not in (sqlite3.SQLITE_CORRUPT, sqlite3.SQLITE_NOTADB):
                    raise
                self.path.replace(self.path.with_suffix(f".bad{int(time.time())}"))
                self._db = _connect(self.path)
        return self._db

    def _rows(self, query, params):
        return [dict(row) for row in self._open().execute(query, params).fetchall()]

    def _transaction(self, fn):
        db = self._open()
        db.execute("BEGIN IMMEDIATE")
        try:
            out = fn(db)
        except BaseException:
            if db.in_transaction:
                db.execute("ROLLBACK")
            raise
        db.execute("COMMIT")
        return out

    async def _run(self, fn, *args):
        return await asyncio.get_running_loop().run_in_executor(self._pool, fn, *args)

    async def get(self, key, default=None):
        rows = await self._run(self._rows, f"SELECT value FROM {KV} WHERE key = ?", (key,))
        return json.loads(rows[0]["value"]) if rows else default

    async def set(self, key, value):
        if not isinstance(key, str):
            raise TypeError("storage keys are strings")
        text = json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode("utf-8", "replace").decode()
        await self._run(self._rows, f"INSERT INTO {KV} VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value", (key, text))

    async def delete(self, key):
        await self._run(self._rows, f"DELETE FROM {KV} WHERE key = ?", (key,))

    async def keys(self):
        return [row["key"] for row in await self._run(self._rows, f"SELECT key FROM {KV} ORDER BY rowid", ())]

    async def sql(self, query, params=()):
        return await self._run(self._rows, query, params)

    async def transaction(self, fn):
        return await self._run(self._transaction, fn)

    async def read(self, fn):
        return await self._run(lambda: fn(self._open()))

    def _maintain(self, erase):
        db = self._open()
        db.set_authorizer(None)
        try:
            if erase:
                db.execute("VACUUM")
            db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        finally:
            db.set_authorizer(_authorize)

    async def maintain(self, *, erase=False):
        await self._run(self._maintain, erase)

    def _close(self):
        if self._db is not None:
            self._db.close()
            self._db = None

    async def close(self):
        await self._run(self._close)
        self._pool.shutdown(wait=False, cancel_futures=True)

    def of(self, plugin_id):
        other = self._peer(plugin_id)
        return SimpleNamespace(get=other.get, keys=other.keys)
