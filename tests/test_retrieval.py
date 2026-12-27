from unittest.mock import Mock

import pytest

from retrieval.repository import Repository
from retrieval.source import DATASET, REVISION, TRAIN, download, validate


def test_train_only(tmp_path, monkeypatch):
    fetch = Mock()
    monkeypatch.setattr("huggingface_hub.hf_hub_download", fetch)
    download(tmp_path)
    fetch.assert_called_once_with(
        DATASET,
        TRAIN,
        repo_type="dataset",
        revision=REVISION,
        local_dir=tmp_path / REVISION,
        token=False,
    )
    for split in ("validation", "test"):
        with pytest.raises(ValueError, match="train"):
            validate([], split)
        assert validate([{"summary": "mic", "price": 1, "split": split}]) == ([], 1, 0)


def test_validation_and_stable_ids():
    row = {"summary": " USB mic ", "price": 42, "category": "Audio"}
    bad = [{}, {"summary": "mic"}, {"summary": " ", "price": 1}, {"summary": 12, "price": 23}]
    bad.extend(
        {**row, "price": x} for x in [None, True, 0, -1, "invalid", float("nan"), float("inf")]
    )
    products, invalid, duplicates = validate(
        [row, *bad, {**row, "summary": "USB  mic", "price": 15}]
    )
    assert (len(products), invalid, duplicates) == (1, len(bad), 1)
    assert products[0].price == 42
    assert products[0].id == validate([{"summary": "USB mic", "price": 50}])[0][0].id


def fixture_data(root, dataset):
    import pyarrow as pa
    import pyarrow.parquet as pq

    for i, filename in enumerate(dataset.files()):
        path = root / dataset.revision / filename
        path.parent.mkdir(parents=True, exist_ok=True)
        pq.write_table(
            pa.table(
                {
                    "summary": ["amp", f"mic{i}", "ignored"],
                    "category": ["Audio"] * 3,
                    "price": [42, 15, 50],
                    "split": ["train", "train", "test"],
                }
            ),
            path,
        )


def test_persistent_resume_and_rebuild(tmp_path, monkeypatch):
    from retrieval.service import Library
    from retrieval.source import DATASETS, Dataset

    library = Library(tmp_path)
    monkeypatch.setitem(DATASETS, "full", Dataset("full", "fixture", 2))
    fixture_data(tmp_path, DATASETS["lite"])
    fixture_data(library.folder("full"), DATASETS["full"])
    assert library.status("full")["rows"] == 6
    assert library.run("full", "validate", 6, 1, 1) == {"valid": 3, "duplicates": 1, "invalid": 2}
    assert library.status("lite")["rows"] == 3
    repo = Repository(tmp_path)
    assert repo.status()["state"] == "missing"
    vector = [0.1] * 384
    encode = Mock(side_effect=[[vector], RuntimeError("stop")])
    monkeypatch.setattr("retrieval.service.encoder", lambda *_: encode)
    with pytest.raises(RuntimeError, match="stop"):
        library.run("lite", "build", 3, 1, 1)
    assert repo.status()["state"] == "partial" and repo.status()["count"] == 1
    encode = Mock(return_value=[vector])
    library.run("lite", "build", 3, 1, 1)
    library.run("lite", "build", 3, 1, 1)
    encode.assert_called_once_with(["mic0"])
    original = repo.status()["collection"]
    with pytest.raises(ValueError, match="Input changed"):
        library.run("lite", "build", 1, 1, 1)
    library.run("full", "rebuild", 6, 1, 1)
    assert library.status("full")["count"] == 3
    encode = Mock(return_value=[[0.0]])
    with pytest.raises(ValueError, match="embeddings"):
        library.run("lite", "rebuild", 1, 1, 1)
    assert repo.status()["collection"] == original and repo.status()["count"] == 2
    encode = Mock(return_value=[vector])
    library.run("lite", "rebuild", 1, 1, 1)
    assert repo.status()["count"] == 1
    assert original not in [c.name for c in repo.client.list_collections()]
    assert library.status("full")["count"] == 3
