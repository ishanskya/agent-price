"""Portable application tables. Keep the original SQLite column names for upgrades."""

from contextlib import contextmanager
from pathlib import Path

from sqlalchemy import (
    Column,
    Float,
    Integer,
    MetaData,
    String,
    Table,
    UnicodeText,
    create_engine,
    inspect,
    select,
)
from sqlalchemy.engine import URL

schema = MetaData()


def key(name):
    return Column(name, String(180), primary_key=True)


feeds = Table(
    "feeds",
    schema,
    Column("id", Integer, primary_key=True),
    Column("category", UnicodeText),
    Column("url", String(1600), unique=True),
    Column("enabled", Integer, default=1),
    sqlite_autoincrement=True,
)
offers = Table(
    "offers",
    schema,
    key("scan"),
    key("id"),
    Column("created", Float),
    Column("link", UnicodeText),
    Column("data", UnicodeText),
)
deliveries = Table(
    "deliveries",
    schema,
    Column("link", String(900), primary_key=True),
    Column("created", Float),
    Column("state", String(32)),
)
surfaced = Table("surfaced", schema, Column("link", String(900), primary_key=True))
limits = Table("limits", schema, key("action"), Column("started", Float))
admins = Table("admins", schema, key("username"), Column("digest", String(256), nullable=False))
runs = Table(
    "workflow_runs",
    schema,
    key("id"),
    Column("scope", String(256), index=True),
    Column("owner", String(180)),
    Column("started", Float),
    Column("payload", UnicodeText),
)
leases = Table(
    "workflow_leases",
    schema,
    key("resource"),
    Column("token", String(36)),
    Column("expires", Float),
)
mutex = Table("app_mutex", schema, key("name"), Column("revision", Integer))


class Database:
    def __init__(self, path=Path(".deals/deals.sqlite3"), url=""):
        self.path = path
        if not url:
            path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            url = URL.create("sqlite", database=str(path.resolve()))
        self.engine = create_engine(url, hide_parameters=True, pool_pre_ping=True)
        with self.engine.begin() as db:
            if self.engine.dialect.name == "sqlite":
                db.exec_driver_sql("BEGIN IMMEDIATE")
            existing = inspect(db).has_table("feeds")
            schema.create_all(db)
            if not db.scalar(select(mutex.c.name)):
                db.execute(mutex.insert().values(name="writes", revision=0))
                if not existing:
                    from deals.store import DEFAULTS

                    db.execute(feeds.insert(), [{"category": c, "url": u} for c, u in DEFAULTS])

    @contextmanager
    def transaction(self):
        # Serialize short check-and-write transactions across API workers.
        with self.engine.begin() as db:
            db.execute(
                mutex.update().where(mutex.c.name == "writes").values(revision=mutex.c.revision + 1)
            )
            yield db

    def add_admin(self, name, digest):
        with self.transaction() as db:
            db.execute(admins.insert().values(username=name, digest=digest))

    def account(self, name):
        with self.engine.connect() as db:
            row = db.execute(select(admins).where(admins.c.username == name)).first()
            return row if row and row.username == name else None

    def configured(self):
        with self.engine.connect() as db:
            return bool(db.scalar(select(admins.c.username).limit(1)))
