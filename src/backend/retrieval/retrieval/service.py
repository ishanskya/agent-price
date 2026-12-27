import json
import sqlite3
from contextlib import closing
from pathlib import Path

from filelock import FileLock

from retrieval.catalog import Catalog, row_count
from retrieval.repository import Repository, spec
from retrieval.source import DATASETS, download, encoder


class Library:
    def __init__(self, root=Path(".retrieval")):
        self.root = root
        root.mkdir(exist_ok=True)

    def lock(self):
        return FileLock(self.root / "run.lock", timeout=0, thread_local=False)

    def folder(self, name):
        return self.root if name == "lite" else self.root / "full"

    def status(self, name):
        folder = self.folder(name)
        dataset = DATASETS[name]
        try:
            rows = row_count(folder, dataset)
        except (FileNotFoundError, ValueError, OSError):
            rows = 0
        path = folder / "index.json"
        index = "missing"
        count = 0
        if path.exists():
            info = json.loads(path.read_text())
            index = info["state"] if info["spec"] == spec(dataset) else "incompatible"
            if index == "complete":
                count = info["target"]
        return {"dataset": name, "rows": rows, "index": index, "count": count}

    def run(self, name, action, limit, batch, encode_batch, progress=None, *, stage=None):
        report = stage or (lambda _: None)
        if not 1 <= batch <= 4096 or min(limit, encode_batch) < 1:
            raise ValueError("Use positive sizes and a write batch <=4096")
        folder = self.folder(name)
        folder.mkdir(exist_ok=True)
        dataset = DATASETS[name]
        if action == "download":
            report("download")
            download(folder, dataset, progress)
            if not row_count(folder, dataset):
                raise ValueError("Empty dataset")
            return
        if action == "status":
            return Repository(folder, dataset).status()
        report("catalog")
        with closing(sqlite3.connect("")) as db:
            catalog = Catalog(db, folder, dataset, limit, batch)
            stats = {
                "valid": catalog.count,
                "invalid": catalog.invalid,
                "duplicates": catalog.duplicates,
            }
            if action == "validate":
                return stats
            if action not in ("build", "rebuild"):
                raise ValueError("Unknown operation")

            def load_encoder():
                report("model")
                return encoder(self.root, encode_batch)

            report("collection")
            Repository(folder, dataset).index(
                catalog,
                load_encoder,
                batch,
                action == "rebuild",
                progress,
                stage=report,
            )
            return stats
