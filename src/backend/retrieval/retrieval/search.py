"""Query the currently published collection without building or downloading anything."""

import math
from dataclasses import dataclass
from functools import lru_cache

from filelock import Timeout

from retrieval.repository import Repository, valid
from retrieval.service import Library
from retrieval.source import DATASETS, encoder


class IndexUnavailable(RuntimeError):
    pass


@dataclass(frozen=True)
class Comparable:
    description: str
    price: float
    category: str


@lru_cache(maxsize=1)
def _embedder(root):
    return encoder(root, 1, offline=True)


def nearest(collection, vector, total: int) -> list[Comparable]:
    if total < 5 or not valid(vector):
        raise IndexUnavailable("Five products and a valid query vector are required.")
    results = collection.query(
        query_embeddings=[vector],
        n_results=min(total, 25),
        include=["documents", "metadatas"],
        where={"split": "train"},
    )
    matches = []
    seen = set()
    for doc, meta in zip(results["documents"][0], results["metadatas"][0], strict=True):
        if not isinstance(doc, str) or not doc.strip() or not isinstance(meta, dict):
            continue
        text = doc.strip()
        price = meta.get("price")
        if (
            meta.get("split") != "train"
            or type(price) not in (float, int)
            or not math.isfinite(price)
            or price <= 0
            or text in seen
        ):
            continue
        seen.add(text)
        matches.append(
            Comparable(text[:1000], float(price), str(meta.get("category") or "Unknown")[:100])
        )
        if len(matches) == 5:
            return matches
    raise IndexUnavailable("Fewer than five valid comparables.")


def search(
    description: str, *, dataset: str = "lite", library: Library | None = None
) -> list[Comparable]:
    library = library or Library()
    folder = library.folder(dataset)
    try:
        with library.lock():
            if (
                not (folder / "index.json").is_file()
                or not (folder / "chroma" / "chroma.sqlite3").is_file()
            ):
                raise IndexUnavailable("Missing collection")
            info, collection = Repository(folder, DATASETS[dataset]).open()
            if (
                info["state"] != "complete"
                or collection.count() != info["target"]
                or info["target"] < 5
            ):
                raise IndexUnavailable("Incomplete collection")
            vector = _embedder(library.root.resolve())([description])[0]
            return nearest(collection, vector, info["target"])
    except Timeout as exc:
        raise IndexUnavailable("Index busy") from exc
    except Exception as exc:
        raise IndexUnavailable("Index or local encoder unavailable") from exc
