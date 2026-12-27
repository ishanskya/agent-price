import json
import logging
import math
from uuid import uuid4

from retrieval.source import DATASETS, MODEL, MODEL_REV


def save(path, info):
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(info))
    temp.replace(path)


def spec(dataset):
    return {
        "dataset": dataset.repo,
        "split": "train",
        "revision": dataset.revision,
        "model": MODEL,
        "model_revision": MODEL_REV,
        "dimensions": 384,
        "version": 1,
    }


def metadata(p):
    return {"price": p.price, "category": p.category, "split": "train"}


def valid(vector):
    return len(vector) == 384 and any(vector) and all(map(math.isfinite, vector))


class Repository:
    def __init__(self, root, dataset=DATASETS["lite"]):
        import chromadb
        from chromadb.config import Settings

        self.client = chromadb.PersistentClient(
            path=str(root / "chroma"), settings=Settings(anonymized_telemetry=False)
        )
        self.path = root / "index.json"
        self.pending = root / "pending.json"
        self.spec = spec(dataset)

    def open(self, path=None):
        info = json.loads((path or self.path).read_text())
        c = self.client.get_collection(info["collection"], embedding_function=None)
        if info["spec"] != self.spec or c.metadata != {**self.spec, "digest": info["digest"]}:
            raise ValueError("Incompatible index. Use ARGS=--rebuild")
        return info, c

    def status(self):
        if not self.path.exists():
            return {"state": "missing"}
        info, c = self.open()
        count = c.count()
        if count > info["target"] or count != info["target"] and info["state"] == "complete":
            raise ValueError("Index count mismatch")
        return {**info, "count": count}

    def index(self, catalog, factory, batch, rebuild=False, progress=None, *, stage):
        old = json.loads(self.path.read_text()) if self.path.exists() else None
        path = self.pending if old and (rebuild or self.pending.exists()) else self.path
        if rebuild or not path.exists():
            name = "products-" + uuid4().hex
            c = self.client.create_collection(
                name, metadata={**self.spec, "digest": catalog.digest}, embedding_function=None
            )
            info = {
                "collection": name,
                "spec": self.spec,
                "digest": catalog.digest,
                "target": catalog.count,
                "state": "partial",
            }
            save(path, info)
        else:
            info, c = self.open(path)
            if info["digest"] != catalog.digest:
                raise ValueError("Input changed. Use ARGS=--rebuild")
        encode = None
        done = 0
        for group in catalog.batches(batch):
            existing = set(c.get(ids=[p.id for p in group], include=[])["ids"])
            missing = [p for p in group if p.id not in existing]
            if missing:
                if info["state"] == "complete":
                    raise ValueError("Damaged index. Use ARGS=--rebuild")
                encode = encode or factory()
                docs = [p.description for p in missing]
                stage("embed")
                vectors = encode(docs)
                if len(vectors) != len(missing) or not all(map(valid, vectors)):
                    raise ValueError("Invalid embeddings")
                stage("write")
                c.upsert(
                    ids=[p.id for p in missing],
                    documents=docs,
                    embeddings=vectors,
                    metadatas=[metadata(p) for p in missing],
                )
            done += len(group)
            if progress:
                progress(done, catalog.count)
        stage("verify")
        if c.count() != catalog.count:
            raise ValueError("Unexpected index count")
        for group in catalog.batches(batch):
            expected = {p.id: p for p in group}
            keys = ["ids", "documents", "metadatas", "embeddings"]
            data = c.get(ids=list(expected), include=keys[1:])
            for uid, doc, meta, vec in zip(*(data[k] for k in keys), strict=True):
                product = expected.pop(uid)
                if doc != product.description or meta != metadata(product) or not valid(vec):
                    raise ValueError("Invalid stored product")
            if expected:
                raise ValueError("Missing products")
        if info["state"] == "complete" and path == self.path:
            return
        stage("publish")
        save(self.path, {**info, "state": "complete"})
        if path == self.pending:
            self.pending.unlink(missing_ok=True)
            if (
                old["collection"] != info["collection"]
                and old["spec"]["dataset"] == self.spec["dataset"]
            ):
                try:
                    previous = self.client.get_collection(
                        old["collection"], embedding_function=None
                    )
                    if previous.metadata == {**old["spec"], "digest": old["digest"]}:
                        self.client.delete_collection(old["collection"])
                except Exception:  # noqa: BLE001 - publication already succeeded
                    logging.getLogger(__name__).warning("Replaced collection could not be removed")
