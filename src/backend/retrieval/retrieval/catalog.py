"""Disk-backed first-occurrence deduplication keeps Full imports bounded."""

import hashlib
import sqlite3

from retrieval.source import Product, validate


def tables(root, dataset):
    import pyarrow.parquet as pq

    for filename in dataset.files():
        path = root / dataset.revision / filename
        if not path.is_file():
            raise FileNotFoundError("Download the training dataset first")
        table = pq.ParquetFile(path)
        if not {"summary", "price", "category"} <= set(table.schema.names):
            raise ValueError("Unexpected dataset schema")
        yield table


def row_count(root, dataset):
    return sum(t.metadata.num_rows for t in tables(root, dataset))


class Catalog:
    def __init__(self, db: sqlite3.Connection, root, dataset, limit, batch):
        self.db = db
        self.invalid = self.duplicates = self.count = 0
        db.execute(
            "CREATE TABLE products (id TEXT UNIQUE, description TEXT, category TEXT, price REAL)"
        )
        digest = hashlib.sha256(b"[")
        for table in tables(root, dataset):
            columns = ["summary", "category", "price"]
            if "split" in table.schema.names:
                columns.append("split")
            for chunk in table.iter_batches(batch_size=batch, columns=columns):
                rows = chunk.slice(0, min(limit, chunk.num_rows)).to_pylist()
                products, bad, dupes = validate(rows)
                self.invalid += bad
                self.duplicates += dupes
                for p in products:
                    if not db.execute(
                        "INSERT OR IGNORE INTO products VALUES (?,?,?,?)",
                        (p.id, p.description, p.category, p.price),
                    ).rowcount:
                        self.duplicates += 1
                        continue
                    # Preserve the original Lite manifest fingerprint without building a list.
                    if self.count:
                        digest.update(b", ")
                    digest.update(repr(p).encode())
                    self.count += 1
                limit -= len(rows)
                if not limit:
                    break
            if not limit:
                break
        digest.update(b"]")
        self.digest = digest.hexdigest()
        if not self.count:
            raise ValueError("No valid products")

    def batches(self, size):
        cursor = self.db.execute("SELECT * FROM products ORDER BY rowid")
        while rows := cursor.fetchmany(size):
            yield [Product(*r) for r in rows]
