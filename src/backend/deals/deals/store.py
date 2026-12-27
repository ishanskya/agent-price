"""Single-user feed settings and expiring selections. No credentials."""

import json
import sqlite3
from contextlib import contextmanager
from dataclasses import asdict
from pathlib import Path
from time import time
from uuid import uuid4

from deals.rss import Feed, Offer, identity

DEFAULTS = [
    ("Electronics", "https://www.dealnews.com/c142/Electronics/?rss=1"),
    ("Computers", "https://www.dealnews.com/c39/Computers/?rss=1"),
    ("Smart Home", "https://www.dealnews.com/f1912/Smart-Home/?rss=1"),
]
BATCH = 4
TTL = 1800


class Conflict(RuntimeError):
    pass


class RateLimited(RuntimeError):
    pass


class Store:
    def __init__(self, path=Path(".deals/deals.sqlite3"), clock=time):
        self.path = path
        self.clock = clock
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with self.transaction() as db:
            db.execute("CREATE TABLE IF NOT EXISTS surfaced(link TEXT PRIMARY KEY)")
            first = db.execute("SELECT 1 FROM sqlite_master WHERE name='feeds'").fetchone() is None
            db.execute(
                "CREATE TABLE IF NOT EXISTS feeds(id INTEGER PRIMARY KEY AUTOINCREMENT,category TEXT,url TEXT UNIQUE,enabled INTEGER DEFAULT 1)"
            )
            if first:
                db.executemany("INSERT INTO feeds(category,url) VALUES (?,?)", DEFAULTS)
            db.execute(
                "CREATE TABLE IF NOT EXISTS offers(scan TEXT,id TEXT,created REAL,link TEXT,data TEXT,PRIMARY KEY(scan,id))"
            )
            db.execute(
                "CREATE TABLE IF NOT EXISTS deliveries(link TEXT PRIMARY KEY,created REAL,state TEXT)"
            )
            db.execute("CREATE TABLE IF NOT EXISTS limits(action TEXT PRIMARY KEY,started REAL)")

    @contextmanager
    def transaction(self):
        db = sqlite3.connect(self.path)
        try:
            with db:
                db.execute("BEGIN IMMEDIATE")
                yield db
        finally:
            db.close()

    def feeds(self, enabled=False):
        with self.transaction() as db:
            return [
                Feed(i, c, url, bool(on))
                for i, c, url, on in db.execute("SELECT * FROM feeds ORDER BY id")
                if on or not enabled
            ]

    def put(self, category, url, enabled, feed_id=None):
        with self.transaction() as db:
            if feed_id is None:
                feed_id = db.execute(
                    "INSERT INTO feeds(category,url,enabled) VALUES(?,?,?)",
                    (category, url, enabled),
                ).lastrowid
            elif not db.execute(
                "UPDATE feeds SET category=?,url=?,enabled=? WHERE id=?",
                (category, url, enabled, feed_id),
            ).rowcount:
                raise Conflict("Unknown feed")
            return Feed(feed_id, category, url, enabled)

    def remove(self, feed_id):
        with self.transaction() as db:
            if not db.execute("DELETE FROM feeds WHERE id=?", (feed_id,)).rowcount:
                raise Conflict("Unknown feed")

    def throttle(self, db, action, interval):
        now = self.clock()
        if db.execute(
            "SELECT 1 FROM limits WHERE action=? AND started>?", (action, now - interval)
        ).fetchone():
            raise RateLimited
        db.execute("INSERT OR REPLACE INTO limits VALUES(?,?)", (action, now))

    def reserve_scan(self):
        with self.transaction() as db:
            self.throttle(db, "scan", 30)

    def prune(self, db):
        db.execute("DELETE FROM offers WHERE created<=?", (self.clock() - TTL,))
        db.execute("DELETE FROM deliveries WHERE created<=?", (self.clock() - 86400,))

    def remember(self, items):
        scan = uuid4().hex
        now = self.clock()
        with self.transaction() as db:
            self.prune(db)
            db.executemany(
                "INSERT INTO offers VALUES(?,?,?,?,?)",
                [(scan, o.source_id, now, identity(o.url), json.dumps(asdict(o))) for o in items],
            )
        return scan

    def recent(self):
        with self.transaction() as db:
            self.prune(db)
            return [
                {"scan_id": scan, "deal": Offer(**json.loads(data)), "state": state}
                for scan, data, state in db.execute(
                    "SELECT o.scan,o.data,d.state FROM offers o LEFT JOIN deliveries d ON d.link=o.link ORDER BY o.created DESC,o.rowid DESC"
                )
            ]

    def claim(self, scan, source_id):
        with self.transaction() as db:
            self.prune(db)
            row = db.execute(
                "SELECT link,data FROM offers WHERE scan=? AND id=?", (scan, source_id)
            ).fetchone()
            if not row:
                raise Conflict("Unknown or expired selection.")
            link, data = row
            if db.execute("SELECT 1 FROM deliveries WHERE link=?", (link,)).fetchone():
                raise Conflict("This offer already has a delivery attempt.")
            self.throttle(db, "send", 10)
            db.execute("INSERT INTO deliveries VALUES(?,?,?)", (link, self.clock(), "pending"))
            return Offer(**json.loads(data))

    def finish(self, offer, state):
        with self.transaction() as db:
            db.execute("UPDATE deliveries SET state=? WHERE link=?", (state, identity(offer.url)))

    def unseen(self, items):
        with self.transaction() as db:
            return [
                o
                for o in items
                if not db.execute(
                    "SELECT 1 FROM surfaced WHERE link=?", (identity(o.url),)
                ).fetchone()
            ]

    def surface(self, offer):
        with self.transaction() as db:
            if not db.execute(
                "INSERT OR IGNORE INTO surfaced VALUES(?)", (identity(offer.url),)
            ).rowcount:
                raise Conflict("Another run already surfaced this offer.")
