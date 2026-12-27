"""Read-only, bounded t-SNE projections of published Chroma collections."""

import json
from functools import lru_cache
from random import Random

from retrieval.repository import Repository, spec, valid
from retrieval.source import DATASETS

SAMPLE_SIZE = 600
SEED = 42


class Unavailable(ValueError):
    pass


def sample(collection, total):
    # Read one seeded window per stratum, spreading reads across the entire
    # insertion order without fetching the full ID list or all vectors.
    rng = Random(SEED)
    strata = 30 if total > SAMPLE_SIZE else 1
    keys = ["ids", "documents", "metadatas", "embeddings"]
    rows = []
    for i in range(strata):
        left = i * total // strata
        right = (i + 1) * total // strata
        size = min(SAMPLE_SIZE, total) // strata
        offset = rng.randint(left, right - size)
        result = collection.get(limit=size, offset=offset, include=keys[1:])
        rows.extend(zip(*(result[key] for key in keys), strict=True))
    if len({r[0] for r in rows}) != min(total, SAMPLE_SIZE) or not all(valid(r[3]) for r in rows):
        raise Unavailable("Incomplete sample. Check the index.")
    return rows


def project(library, name, dimensions):
    folder = library.folder(name)
    with library.lock():
        path = folder / "index.json"
        if not path.exists() or not (folder / "chroma" / "chroma.sqlite3").is_file():
            raise Unavailable("Build the index first.")
        info = json.loads(path.read_text())
        if info["state"] != "complete" or info["spec"] != spec(DATASETS[name]):
            raise Unavailable("A compatible, completed index is required.")
        if info["target"] < 3:
            raise Unavailable("At least three indexed products are required.")
        return _project(
            folder.resolve(), name, dimensions, info["collection"], info["digest"], info["target"]
        )


@lru_cache(maxsize=4)
def _project(folder, name, dimensions, collection_id, digest, total):
    import numpy as np
    from sklearn.manifold import TSNE
    from threadpoolctl import threadpool_limits

    info, collection = Repository(folder, DATASETS[name]).open()
    if collection.name != collection_id or digest != info["digest"] or collection.count() != total:
        raise Unavailable("The index changed. Refresh and retry.")
    rows = sample(collection, total)
    vectors = np.asarray([row[3] for row in rows], dtype=np.float32)
    if not np.any(vectors != vectors[0]):
        raise Unavailable("The sample needs distinct embeddings.")
    with threadpool_limits(limits=1, user_api="openmp"):
        coords = TSNE(
            n_components=dimensions,
            random_state=SEED,
            perplexity=min(30, max(1, (len(rows) - 1) / 3)),
            n_jobs=1,
        ).fit_transform(vectors)
    if not np.isfinite(coords).all():
        raise Unavailable("Projection failed. Check the index.")
    return {
        "dataset": name,
        "dimensions": dimensions,
        "total": total,
        "points": [
            {
                "description": doc[:320],
                "category": meta["category"],
                "price": meta["price"],
                "coordinates": point.tolist(),
            }
            for (_, doc, meta, _), point in zip(rows, coords, strict=True)
        ],
    }
