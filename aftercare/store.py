"""SQLite transactional store for a single local simulator installation.

BEGIN IMMEDIATE serializes snapshot mutation. This is not a production multi-tenant
database; actor ownership is additionally enforced by the service on every read/write.
"""
import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

from .fixtures import demo_world


def uid(prefix: str) -> str:
    return f"{prefix}_{uuid4().hex}"


class Store:
    def __init__(self, path: str | Path):
        self.path = str(path)
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as c:
            c.executescript("""
            PRAGMA journal_mode=WAL;
            CREATE TABLE IF NOT EXISTS world(id INTEGER PRIMARY KEY CHECK(id=1),body TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS records(kind TEXT,id TEXT,actor TEXT,body TEXT,
                PRIMARY KEY(kind,id));
            CREATE TABLE IF NOT EXISTS events(seq INTEGER PRIMARY KEY AUTOINCREMENT,
                actor TEXT,kind TEXT,body TEXT,created_at TEXT DEFAULT CURRENT_TIMESTAMP);
            CREATE INDEX IF NOT EXISTS actor_records ON records(kind,actor);
            """)
            c.execute("INSERT OR IGNORE INTO world VALUES(1,?)", (json.dumps(demo_world()),))

    def connect(self):
        c = sqlite3.connect(self.path, timeout=15)
        c.row_factory = sqlite3.Row
        return c

    @contextmanager
    def transaction(self):
        c = self.connect()
        try:
            c.execute("BEGIN IMMEDIATE")
            yield c
            c.commit()
        except Exception:
            c.rollback()
            raise
        finally:
            c.close()

    @staticmethod
    def world(c):
        return json.loads(c.execute("SELECT body FROM world WHERE id=1").fetchone()[0])

    @staticmethod
    def save_world(c, world):
        c.execute("UPDATE world SET body=? WHERE id=1", (json.dumps(world),))

    @staticmethod
    def get(c, kind, id_, actor=None):
        row = c.execute("SELECT actor,body FROM records WHERE kind=? AND id=?", (kind, id_)).fetchone()
        if not row or (actor is not None and row["actor"] != actor):
            return None
        return json.loads(row["body"])

    @staticmethod
    def put(c, kind, id_, actor, body):
        c.execute("INSERT INTO records VALUES(?,?,?,?) ON CONFLICT(kind,id) DO UPDATE SET body=excluded.body",
                  (kind, id_, actor, json.dumps(body, ensure_ascii=False)))

    @staticmethod
    def list(c, kind, actor):
        return [json.loads(r[0]) for r in c.execute(
            "SELECT body FROM records WHERE kind=? AND actor=? ORDER BY rowid DESC", (kind, actor))]

    @staticmethod
    def event(c, actor, kind, body):
        c.execute("INSERT INTO events(actor,kind,body) VALUES(?,?,?)",
                  (actor, kind, json.dumps(body, ensure_ascii=False)))

    @staticmethod
    def events(c, actor):
        return [{"seq": r["seq"], "kind": r["kind"], "data": json.loads(r["body"]),
                 "created_at": r["created_at"]} for r in c.execute(
                     "SELECT * FROM events WHERE actor=? ORDER BY seq DESC LIMIT 150", (actor,))]
