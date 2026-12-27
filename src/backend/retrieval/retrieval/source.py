import hashlib
import math
from dataclasses import dataclass
from pathlib import Path

DATASET = "ed-donner/items_lite"
REVISION = "057ae6b7731e35538897c976e391e76fbb729006"
TRAIN = "data/train-00000-of-00001.parquet"
MODEL = "sentence-transformers/all-MiniLM-L6-v2"
MODEL_REV = "1110a243fdf4706b3f48f1d95db1a4f5529b4d41"


FULL_REVISION = "3c84686be81afacd8e576a464a264e1a33b091b6"


@dataclass(frozen=True)
class Dataset:
    name: str
    revision: str
    shards: int = 1

    @property
    def repo(self):
        return f"ed-donner/items_{self.name}"

    def files(self):
        for i in range(self.shards):
            yield f"data/train-{i:05d}-of-{self.shards:05d}.parquet"


DATASETS = {"lite": Dataset("lite", REVISION), "full": Dataset("full", FULL_REVISION)}


def download(root: Path, dataset=DATASETS["lite"], progress=None):
    from huggingface_hub import hf_hub_download

    for number, filename in enumerate(dataset.files(), 1):
        hf_hub_download(
            dataset.repo,
            filename,
            repo_type="dataset",
            revision=dataset.revision,
            local_dir=root / dataset.revision,
            token=False,
        )
        if progress:
            progress(number, dataset.shards)


def model_path(root, *, offline=False):
    from huggingface_hub import snapshot_download

    # A weight file alone does not mean a prior download finished.
    ready = root / f"{MODEL_REV}.ready"
    path = snapshot_download(
        MODEL,
        local_files_only=offline or ready.exists(),
        revision=MODEL_REV,
        token=False,
        cache_dir=root / "models",
        allow_patterns=["*.json", "*.txt", "model.safetensors", "1_Pooling/config.json"],
        ignore_patterns=["onnx/*", "openvino/*"],
    )
    if not offline:
        ready.touch()
    return path


@dataclass(frozen=True)
class Product:
    id: str
    description: str
    category: str
    price: float


def validate(rows, split="train"):
    if split != "train":
        raise ValueError("Only train is supported")
    products = {}
    invalid = duplicates = 0
    for row in rows:
        text = row.get("summary")
        price = row.get("price")
        category = row.get("category")
        if (
            not isinstance(text, str)
            or not text.strip()
            or type(price) not in (float, int)
            or not math.isfinite(price)
            or price <= 0
            or row.get("split", "train") != "train"
        ):
            invalid += 1
            continue
        text = text.strip()
        uid = hashlib.sha256(" ".join(text.split()).encode()).hexdigest()
        if uid in products:
            duplicates += 1
            continue
        products[uid] = Product(
            uid,
            text,
            (category.strip() if isinstance(category, str) else "") or "Unknown",
            float(price),
        )
    return list(products.values()), invalid, duplicates


def encoder(root, batch_size, *, offline=False):
    from sentence_transformers import SentenceTransformer

    model = SentenceTransformer(
        model_path(root, offline=offline), local_files_only=True, device="cpu"
    )
    return lambda texts: model.encode(
        texts, batch_size=batch_size, show_progress_bar=False
    ).tolist()
