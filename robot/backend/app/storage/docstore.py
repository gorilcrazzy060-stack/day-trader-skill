"""Tiny document store used for the terminal's own state (users, decisions, paper account, positions, alerts ...).

Three backends with the same interface:
  * MemoryDocStore  - tests / throw-away demos
  * SqliteDocStore  - standard library sqlite3, zero dependencies (local runs without PostgreSQL)
  * SqlDocStore     - SQLAlchemy (PostgreSQL in Docker). One table: terminal_documents.

All read-modify-write sequences in services run under `store.lock` (single API process).
"""
from __future__ import annotations

import json
import sqlite3
import threading
from typing import Any


class DocStore:
    lock: threading.RLock

    def put(self, kind: str, key: str, doc: dict) -> None: ...
    def get(self, kind: str, key: str) -> dict | None: ...
    def list(self, kind: str, limit: int | None = None, newest_first: bool = True) -> list[dict]: ...
    def delete(self, kind: str, key: str) -> None: ...
    def next_id(self, kind: str) -> int: ...
    def items(self, kind: str, limit: int | None = None) -> list[tuple[str, dict]]: ...      # en yeni `limit` kayıt, eskiden yeniye
    def counter(self, name: str) -> int: ...
    def replace(self, kinds: list[str], rows: list, counters: dict[str, int]) -> None: ...   # ya hepsi yazılır ya hiçbiri; sayaç geri gitmez


class MemoryDocStore(DocStore):
    def __init__(self) -> None:
        self.lock = threading.RLock()
        self._d: dict[str, dict[str, tuple[int, str]]] = {}
        self._seq = 0
        self._ids: dict[str, int] = {}

    def put(self, kind, key, doc):
        with self.lock:
            self._seq += 1
            self._d.setdefault(kind, {})[key] = (self._seq, json.dumps(doc))

    def get(self, kind, key):
        with self.lock:
            row = self._d.get(kind, {}).get(key)
            return json.loads(row[1]) if row else None

    def list(self, kind, limit=None, newest_first=True):
        with self.lock:
            rows = sorted(self._d.get(kind, {}).values(), key=lambda r: r[0], reverse=newest_first)
            if limit:
                rows = rows[:limit]
            return [json.loads(r[1]) for r in rows]

    def delete(self, kind, key):
        with self.lock:
            self._d.get(kind, {}).pop(key, None)

    def next_id(self, kind):
        with self.lock:
            self._ids[kind] = self._ids.get(kind, 0) + 1
            return self._ids[kind]

    def items(self, kind, limit=None):
        with self.lock:
            rows = sorted(((v[0], k, v[1]) for k, v in self._d.get(kind, {}).items()), reverse=True)[:limit or None]
            return [(k, json.loads(d)) for _, k, d in reversed(rows)]

    def counter(self, name):
        with self.lock:
            return self._ids.get(name, 0)

    def replace(self, kinds, rows, counters):
        with self.lock:
            new = {k: {} for k in kinds}
            for i, (kind, key, doc) in enumerate(rows, 1):
                new[kind][key] = (self._seq + i, json.dumps(doc))
            self._d.update(new); self._seq += len(rows)
            for n, v in counters.items():
                self._ids[n] = max(self._ids.get(n, 0), v)


class SqliteDocStore(DocStore):
    def __init__(self, path: str) -> None:
        self.lock = threading.RLock()
        self._db = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        self._db.execute("PRAGMA journal_mode=WAL")
        self._db.execute("CREATE TABLE IF NOT EXISTS docs (kind TEXT NOT NULL, key TEXT NOT NULL, seq INTEGER NOT NULL, data TEXT NOT NULL, PRIMARY KEY(kind, key))")
        self._db.execute("CREATE TABLE IF NOT EXISTS counters (name TEXT PRIMARY KEY, value INTEGER NOT NULL)")
        self._db.execute("CREATE INDEX IF NOT EXISTS ix_docs_kind_seq ON docs(kind, seq)")

    def _seq(self) -> int:
        return self.next_id("__seq__")

    def put(self, kind, key, doc):
        with self.lock:
            self._db.execute("INSERT INTO docs(kind,key,seq,data) VALUES(?,?,?,?) ON CONFLICT(kind,key) DO UPDATE SET seq=excluded.seq, data=excluded.data",
                             (kind, key, self._seq(), json.dumps(doc)))

    def get(self, kind, key):
        with self.lock:
            r = self._db.execute("SELECT data FROM docs WHERE kind=? AND key=?", (kind, key)).fetchone()
            return json.loads(r[0]) if r else None

    def list(self, kind, limit=None, newest_first=True):
        with self.lock:
            q = f"SELECT data FROM docs WHERE kind=? ORDER BY seq {'DESC' if newest_first else 'ASC'}" + (f" LIMIT {int(limit)}" if limit else "")
            return [json.loads(r[0]) for r in self._db.execute(q, (kind,)).fetchall()]

    def delete(self, kind, key):
        with self.lock:
            self._db.execute("DELETE FROM docs WHERE kind=? AND key=?", (kind, key))

    def next_id(self, kind):
        with self.lock:
            self._db.execute("INSERT INTO counters(name,value) VALUES(?,1) ON CONFLICT(name) DO UPDATE SET value=value+1", (kind,))
            return int(self._db.execute("SELECT value FROM counters WHERE name=?", (kind,)).fetchone()[0])

    def items(self, kind, limit=None):
        with self.lock:
            q = "SELECT key,data FROM docs WHERE kind=? ORDER BY seq DESC" + (f" LIMIT {int(limit)}" if limit else "")
            return [(k, json.loads(d)) for k, d in reversed(self._db.execute(q, (kind,)).fetchall())]

    def counter(self, name):
        with self.lock:
            r = self._db.execute("SELECT value FROM counters WHERE name=?", (name,)).fetchone()
            return int(r[0]) if r else 0

    def replace(self, kinds, rows, counters):
        up = "INSERT INTO counters(name,value) VALUES(?,?) ON CONFLICT(name) DO UPDATE SET value=max(value,excluded.value)"
        with self.lock:
            seq = self.counter("__seq__")
            self._db.execute("BEGIN IMMEDIATE")
            try:
                self._db.executemany("DELETE FROM docs WHERE kind=?", [(k,) for k in kinds])
                self._db.executemany("INSERT INTO docs(kind,key,seq,data) VALUES(?,?,?,?)", [(k, key, seq + i, json.dumps(d)) for i, (k, key, d) in enumerate(rows, 1)])
                self._db.executemany(up, [*counters.items(), ("__seq__", seq + len(rows))])
                self._db.execute("COMMIT")
            except BaseException:
                self._db.execute("ROLLBACK")
                raise


class SqlDocStore(DocStore):
    """SQLAlchemy backend (PostgreSQL). Created lazily so that importing this module never requires SQLAlchemy."""

    def __init__(self, engine: Any) -> None:
        import sqlalchemy as sa

        self.lock = threading.RLock()
        self._sa = sa
        self._engine = engine
        md = sa.MetaData()
        self._t = sa.Table("terminal_documents", md, sa.Column("kind", sa.String(40), primary_key=True),
                           sa.Column("key", sa.String(200), primary_key=True), sa.Column("seq", sa.BigInteger, nullable=False, index=True),
                           sa.Column("data", sa.Text, nullable=False))
        self._c = sa.Table("terminal_counters", md, sa.Column("name", sa.String(60), primary_key=True), sa.Column("value", sa.BigInteger, nullable=False))
        md.create_all(engine)

    def next_id(self, kind):
        sa = self._sa
        with self.lock, self._engine.begin() as cx:
            row = cx.execute(sa.select(self._c.c.value).where(self._c.c.name == kind)).first()
            if row is None:
                cx.execute(sa.insert(self._c).values(name=kind, value=1))
                return 1
            cx.execute(sa.update(self._c).where(self._c.c.name == kind).values(value=row[0] + 1))
            return int(row[0]) + 1

    def put(self, kind, key, doc):
        sa = self._sa
        seq = self.next_id("__seq__")
        with self.lock, self._engine.begin() as cx:
            r = cx.execute(sa.update(self._t).where(self._t.c.kind == kind, self._t.c.key == key).values(seq=seq, data=json.dumps(doc)))
            if r.rowcount == 0:
                cx.execute(sa.insert(self._t).values(kind=kind, key=key, seq=seq, data=json.dumps(doc)))

    def get(self, kind, key):
        sa = self._sa
        with self.lock, self._engine.connect() as cx:
            row = cx.execute(sa.select(self._t.c.data).where(self._t.c.kind == kind, self._t.c.key == key)).first()
            return json.loads(row[0]) if row else None

    def list(self, kind, limit=None, newest_first=True):
        sa = self._sa
        q = sa.select(self._t.c.data).where(self._t.c.kind == kind).order_by(self._t.c.seq.desc() if newest_first else self._t.c.seq.asc())
        if limit:
            q = q.limit(limit)
        with self.lock, self._engine.connect() as cx:
            return [json.loads(r[0]) for r in cx.execute(q).all()]

    def delete(self, kind, key):
        sa = self._sa
        with self.lock, self._engine.begin() as cx:
            cx.execute(sa.delete(self._t).where(self._t.c.kind == kind, self._t.c.key == key))

    def items(self, kind, limit=None):
        sa = self._sa
        q = sa.select(self._t.c.key, self._t.c.data).where(self._t.c.kind == kind).order_by(self._t.c.seq.desc())
        if limit:
            q = q.limit(limit)
        with self.lock, self._engine.connect() as cx:
            return [(r[0], json.loads(r[1])) for r in reversed(cx.execute(q).all())]

    def counter(self, name):
        sa = self._sa
        with self.lock, self._engine.connect() as cx:
            r = cx.execute(sa.select(self._c.c.value).where(self._c.c.name == name)).first()
            return int(r[0]) if r else 0

    def replace(self, kinds, rows, counters):
        sa = self._sa
        with self.lock, self._engine.begin() as cx:
            old = {r[0]: int(r[1]) for r in cx.execute(sa.select(self._c.c.name, self._c.c.value)).all()}
            seq = old.get("__seq__", 0)
            cx.execute(sa.delete(self._t).where(self._t.c.kind.in_(kinds)))
            data = [{"kind": k, "key": key, "seq": seq + i, "data": json.dumps(d)} for i, (k, key, d) in enumerate(rows, 1)]
            for i in range(0, len(data), 200):
                cx.execute(sa.insert(self._t), data[i:i + 200])
            for n, v in {**counters, "__seq__": seq + len(rows)}.items():
                if n not in old:
                    cx.execute(sa.insert(self._c).values(name=n, value=v))
                elif v > old[n]:
                    cx.execute(sa.update(self._c).where(self._c.c.name == n).values(value=v))


_STORE: DocStore | None = None


def get_store() -> DocStore:
    """DOCSTORE=sql -> SQLAlchemy engine from app.db.session; DOCSTORE=memory; default: sqlite file (DOCUMENT_STORE_PATH)."""
    global _STORE
    if _STORE is not None:
        return _STORE
    import os

    mode = os.environ.get("DOCSTORE", "sqlite").lower()
    if mode == "sql":
        from app.db.session import engine

        _STORE = SqlDocStore(engine)
    elif mode == "memory":
        _STORE = MemoryDocStore()
    else:
        _STORE = SqliteDocStore(os.environ.get("DOCUMENT_STORE_PATH") or "terminal_state.db")
    return _STORE


def set_store(store: DocStore | None) -> None:
    global _STORE
    _STORE = store
