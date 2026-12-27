"""Shared feed settings and expiring selections. No credentials."""

import json
from dataclasses import asdict
from pathlib import Path
from time import time
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from deals.database import Database, deliveries, feeds, limits, offers, surfaced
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


class Store(Database):
    def __init__(self, path=Path(".deals/deals.sqlite3"), clock=time, *, url=""):
        self.clock = clock
        super().__init__(path, url)

    def add_admin(self, name, digest):
        try:
            super().add_admin(name, digest)
        except IntegrityError as exc:
            raise Conflict("Duplicate administrator") from exc

    def feeds(self, enabled=False):
        with self.engine.connect() as db:
            return [
                Feed(i, c, url, bool(on))
                for i, c, url, on in db.execute(select(feeds).order_by(feeds.c.id))
                if on or not enabled
            ]

    def put(self, category, url, enabled, feed_id=None):
        values = {"category": category, "url": url, "enabled": int(enabled)}
        try:
            with self.transaction() as db:
                if feed_id is None:
                    feed_id = db.execute(feeds.insert().values(**values)).inserted_primary_key[0]
                elif not db.execute(
                    feeds.update().where(feeds.c.id == feed_id).values(**values)
                ).rowcount:
                    raise Conflict("Unknown feed")
                return Feed(feed_id, category, url, enabled)
        except IntegrityError as exc:
            raise Conflict("This feed already exists.") from exc

    def remove(self, feed_id):
        with self.transaction() as db:
            if not db.execute(feeds.delete().where(feeds.c.id == feed_id)).rowcount:
                raise Conflict("Unknown feed")

    def throttle(self, db, action, interval):
        now = self.clock()
        match = limits.c.action == action
        last = db.scalar(select(limits.c.started).where(match))
        if last is not None and last > now - interval:
            raise RateLimited
        db.execute(limits.delete().where(match))
        db.execute(limits.insert().values(action=action, started=now))

    def reserve_scan(self, owner=None):
        with self.transaction() as db:
            self.throttle(db, "scan" if not owner else "scan:" + owner, 30)

    def prune(self, db):
        db.execute(offers.delete().where(offers.c.created <= self.clock() - TTL))
        db.execute(deliveries.delete().where(deliveries.c.created <= self.clock() - 86400))

    def remember(self, items):
        scan = uuid4().hex
        now = self.clock()
        with self.transaction() as db:
            self.prune(db)
            rows = [
                {
                    "scan": scan,
                    "id": o.source_id,
                    "created": now,
                    "link": identity(o.url),
                    "data": json.dumps(asdict(o)),
                }
                for o in items
            ]
            if rows:
                db.execute(offers.insert(), rows)
        return scan

    def recent(self):
        with self.transaction() as db:
            self.prune(db)
            query = (
                select(offers.c.scan, offers.c.data, deliveries.c.state)
                .select_from(offers.outerjoin(deliveries, deliveries.c.link == offers.c.link))
                .order_by(offers.c.created.desc(), offers.c.id.desc())
            )
            return [
                {"scan_id": s, "deal": Offer(**json.loads(d)), "state": state}
                for s, d, state in db.execute(query)
            ]

    def claim(self, scan, source_id):
        with self.transaction() as db:
            self.prune(db)
            row = db.execute(
                select(offers.c.link, offers.c.data).where(
                    offers.c.scan == scan, offers.c.id == source_id
                )
            ).first()
            if not row:
                raise Conflict("Unknown or expired selection.")
            link, data = row
            if db.scalar(select(deliveries.c.link).where(deliveries.c.link == link)):
                raise Conflict("This offer already has a delivery attempt.")
            self.throttle(db, "send", 10)
            db.execute(deliveries.insert().values(link=link, created=self.clock(), state="pending"))
            return Offer(**json.loads(data))

    def finish(self, offer, state):
        with self.transaction() as db:
            db.execute(
                deliveries.update()
                .where(deliveries.c.link == identity(offer.url))
                .values(state=state)
            )

    def unseen(self, items):
        with self.engine.connect() as db:
            return [
                o
                for o in items
                if not db.scalar(select(surfaced.c.link).where(surfaced.c.link == identity(o.url)))
            ]

    def surface(self, offer):
        try:
            with self.transaction() as db:
                db.execute(surfaced.insert().values(link=identity(offer.url)))
        except IntegrityError as exc:
            raise Conflict("Another run already surfaced this offer.") from exc
