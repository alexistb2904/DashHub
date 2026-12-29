---
title: Storage
description: Keep keys, values and SQL tables that outlive a restart.
order: 40
---

# Storage

```python
await self.storage.set("habits", {"read": ["2026-12-01", "2026-12-02"]})
habits = await self.storage.get("habits", {})
```

`self.storage` keeps data that must outlive a restart, such as a history or a streak. Each plugin has its own SQLite database, the file `storage/<id>.db` in DashHub's data folder. Updating the plugin replaces its folder but leaves the database alone, so keep the id the same from one release to the next.

Every method is a coroutine: `await` it. The work runs on a thread of its own for each plugin, one call after the other, so storage never blocks DashHub and two calls of the same plugin never overlap.

## Keys and values

| Method                   | Meaning                                                                                                                                                                      |
| ------------------------ | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `get(key, default=None)` | The value saved under `key`, or `default`. Changing what it returns changes nothing on disk: call `set()` again.                                                             |
| `set(key, value)`        | Saves `value` under `key` right away. `key` is a string. `value` is anything JSON can hold, and it comes back as JSON gives it: tuples as lists, dictionary keys as strings. |
| `delete(key)`            | Removes `key`. Does nothing if it isn't there.                                                                                                                               |
| `keys()`                 | The list of saved keys, oldest first.                                                                                                                                        |

Each key is a row of its own, so `set()` and `delete()` write only that key. Split growing data over several keys, such as one per habit or one per month, and each write stays small.

## SQL

When keys and values aren't enough (a history to filter by date, totals to compute), create your own tables in the same database.

```python
await self.storage.sql("CREATE TABLE IF NOT EXISTS done (habit TEXT, day TEXT, PRIMARY KEY (habit, day))")
await self.storage.sql("INSERT OR IGNORE INTO done VALUES (?, ?)", ("read", "2026-12-04"))
rows = await self.storage.sql("SELECT habit, COUNT(*) AS days FROM done GROUP BY habit")
```

| Method                  | Meaning                                                                                                                                                                                                                                                      |
| ----------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `sql(query, params=())` | Runs one statement with `?` parameters and returns its rows as a list of dictionaries. A write is saved as soon as it ends.                                                                                                                                  |
| `transaction(fn)`       | Calls `fn(db)` on the storage thread, inside one transaction, and returns what it returns. `db` is the `sqlite3.Connection`: use `db.execute()` and `db.executemany()`. If `fn` raises, nothing it wrote is kept. `fn` is a plain function, not a coroutine. |

The keys and values live in the table `dashhub_kv`. Leave it to the methods above. To change your tables from one release to the next, keep a schema number in `PRAGMA user_version`.

A plugin's SQL reaches its own database only. `ATTACH`, `DETACH` and the pragmas that change the database are refused. The pragmas that read the schema (`table_info`, `table_list`, `index_list`, `index_info`, `foreign_key_list`) work, and so do `user_version` and `foreign_keys`.

## Reading another plugin's keys

```python
streaks = await self.storage.of("habits").get("streaks", {})
```

`of(plugin_id)` gives read-only access to the keys of another installed plugin: `get()` and `keys()`, nothing else. Its own tables stay out of reach. It raises `LookupError` when no such plugin is installed, and `PermissionError` when that plugin sets `private_storage = True`. Set it when your keys hold anything personal, such as tokens or a history of what the user did.

## Limits and safety

A database holds at most 10 MB, your tables included. Past that, the write raises `sqlite3.OperationalError` ("database or disk is full") and the database stays as it was. Each write is an SQLite transaction, so a crash or a power cut leaves either the old data or the new. If the file can't be read as a database, it is set aside as `<id>.bad<time>` and an empty one takes its place.

The database doesn't reach the screens by itself. To show stored data in a widget, `publish()` what the widget needs, and it arrives in `state` like the rest of the plugin's state. Use `redact()` to keep part of it from view-only screens.
