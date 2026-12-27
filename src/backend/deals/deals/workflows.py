"""Persist per-run snapshots and renew exclusive, expiring worker leases."""

import json
from threading import Event, Thread
from time import time
from uuid import uuid4

from sqlalchemy import select

from deals.database import leases, runs


class Busy(Exception):
    pass


class Lease:
    def __init__(self, store, resource, uid=None):
        self.store = store
        self.resource = resource
        self.token = uid or uuid4().hex
        self.stop = Event()
        with store.transaction() as db:
            db.execute(leases.delete().where(leases.c.expires <= time()))
            if db.scalar(select(leases.c.token).where(leases.c.resource == resource)):
                raise Busy
            db.execute(
                leases.insert().values(resource=resource, token=self.token, expires=time() + 120)
            )
        Thread(target=self.renew, daemon=True).start()

    def renew(self):
        while not self.stop.wait(30):
            with self.store.transaction() as db:
                if not db.execute(
                    leases.update().where(leases.c.token == self.token).values(expires=time() + 120)
                ).rowcount:
                    return

    def release(self):
        self.stop.set()
        with self.store.transaction() as db:
            db.execute(leases.delete().where(leases.c.token == self.token))

    def save(self, scope, owner, data):
        with self.store.transaction() as db:
            if not db.scalar(
                select(leases.c.token).where(
                    leases.c.token == self.token, leases.c.expires > time()
                )
            ):
                raise Busy
            payload = json.dumps(data)
            uid = data["id"]
            if not db.execute(
                runs.update().where(runs.c.id == uid).values(payload=payload)
            ).rowcount:
                db.execute(
                    runs.insert().values(
                        id=uid, owner=owner, scope=scope, started=time(), payload=payload
                    )
                )


def snapshot(store, scope=None, uid=None, owner=None):
    query = select(runs.c.payload)
    if scope is not None:
        query = query.where(runs.c.scope == scope)
    if uid is not None:
        query = query.where(runs.c.id == str(uid))
    if owner is not None:
        query = query.where(runs.c.owner == owner)
    with store.engine.connect() as db:
        payload = db.scalar(query.order_by(runs.c.started.desc()).limit(1))
        return json.loads(payload) if payload else None


def active(store, resource, uid):
    with store.engine.connect() as db:
        return bool(
            db.scalar(
                select(leases.c.token).where(
                    leases.c.resource == resource, leases.c.expires > time(), leases.c.token == uid
                )
            )
        )
