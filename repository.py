"""Persistence only. To swap to Postgres/Mongo, implement Repo again."""
import json, sqlite3
from contextlib import contextmanager
from datetime import datetime
from typing import Protocol

VERSION = 1

class Repo(Protocol):
    def get(self, kind: str, id: int) -> dict | None: ...
    def by_key(self, kind: str, key: str) -> dict | None: ...
    def list(self, kind: str, **filters) -> list[dict]: ...
    def upsert(self, kind: str, key: str, data: dict) -> dict: ...
    def soft_delete(self, kind: str, id: int) -> None: ...

def now() -> str: return datetime.now().isoformat()

class SQLiteRepo:
    def __init__(self, path="data.db"):
        self.db = sqlite3.connect(path, isolation_level=None, timeout=10, check_same_thread=False)
        self.db.execute("""CREATE TABLE IF NOT EXISTS records(id INTEGER PRIMARY KEY, kind TEXT, key TEXT,
            data TEXT, version INTEGER, created_at TEXT, updated_at TEXT, deleted_at TEXT, UNIQUE(kind,key))""")

    @contextmanager
    def tx(self):
        self.db.execute("BEGIN IMMEDIATE")
        try:
            yield self
            self.db.execute("COMMIT")
        except BaseException:
            self.db.execute("ROLLBACK")
            raise

    def _rows(self, where, args):
        q = f"SELECT id,key,data,version,created_at,updated_at FROM records WHERE deleted_at IS NULL AND {where} ORDER BY id"
        # Migration point: add defaults here when VERSION increases.
        return [{**json.loads(d), "id": i, "key": k, "schemaVersion": v, "createdAt": c, "updatedAt": u}
                for i, k, d, v, c, u in self.db.execute(q, args)]

    def get(self, kind, id): return next(iter(self._rows("kind=? AND id=?", (kind, id))), None)
    def by_key(self, kind, key): return next(iter(self._rows("kind=? AND key=?", (kind, key))), None)
    def list(self, kind, **f):
        return [r for r in self._rows("kind=?", (kind,)) if all(r.get(k) == v for k, v in f.items())]

    def upsert(self, kind, key, data):
        meta = {"id", "key", "schemaVersion", "createdAt", "updatedAt"}
        body = json.dumps({k: v for k, v in data.items() if k not in meta})
        t = now()
        self.db.execute("""INSERT INTO records(kind,key,data,version,created_at,updated_at) VALUES(?,?,?,?,?,?)
            ON CONFLICT(kind,key) DO UPDATE SET data=excluded.data, version=excluded.version,
            updated_at=excluded.updated_at, deleted_at=NULL""", (kind, key, body, VERSION, t, t))
        return self.by_key(kind, key)

    def soft_delete(self, kind, id):
        self.db.execute("UPDATE records SET deleted_at=? WHERE kind=? AND id=?", (now(), kind, id))
