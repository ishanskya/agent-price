from secrets import token_hex
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from pricing_api.credentials import hash_password
from pricing_api.main import create_app
from pricing_api.routers.admin import get_jobs
from pricing_api.services.jobs import Jobs
from pricing_api.settings import Settings, get_settings
from retrieval.projection import SAMPLE_SIZE, sample
from retrieval.service import Library


def test_seeded_sample_is_bounded():
    collection = Mock()

    def fetch(limit, offset, include):
        return {
            "ids": list(range(offset, offset + limit)),
            "documents": ["sample"] * limit,
            "metadatas": [{}] * limit,
            "embeddings": [[0.1] * 384] * limit,
        }

    collection.get.side_effect = fetch
    first = sample(collection, 1_000_000)
    assert sum(call.kwargs["limit"] for call in collection.get.call_args_list) == SAMPLE_SIZE
    assert first == sample(collection, 1_000_000)
    assert first[0][0] < 50_000 and first[-1][0] > 950_000


def test_projection_security_and_empty_state(tmp_path):
    app = create_app()
    auth = ("tester", token_hex())
    settings = Settings(
        _env_file=None, admin_username=auth[0], admin_password_hash=hash_password(auth[1])
    )
    library = Library(tmp_path)
    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_jobs] = lambda: Jobs(library)
    with TestClient(app) as api:
        url = "/api/admin/projection"
        body = {"dataset": "lite"}
        headers = {"x-capstone-admin": "1"}
        assert api.post(url, json=body).status_code == 401
        assert api.post(url, json=body, auth=auth).status_code == 403
        assert (
            api.post(url, json={**body, "dimensions": 4}, auth=auth, headers=headers).status_code
            == 422
        )
        assert api.post(url, json=body, auth=auth, headers=headers).status_code == 409
        with library.lock():
            assert api.post(url, json=body, auth=auth, headers=headers).status_code == 409
    assert not (tmp_path / "chroma").exists()


@pytest.mark.parametrize("dimensions", [2, 3])
def test_real_small_projection(tmp_path, dimensions, monkeypatch):
    import pyarrow as pa
    import pyarrow.parquet as pq

    from retrieval.projection import Unavailable, project
    from retrieval.source import REVISION, TRAIN

    path = tmp_path / REVISION / TRAIN
    path.parent.mkdir(parents=True)
    pq.write_table(
        pa.table({"summary": list("abcd"), "price": [1, 2, 3, 4], "category": ["Audio"] * 4}), path
    )
    library = Library(tmp_path)

    def encode(docs):
        return [[float(i == ord(doc) - 97) for i in range(384)] for doc in docs]

    monkeypatch.setattr("retrieval.service.encoder", lambda *_: encode)
    library.run("lite", "rebuild", 2, 4, 4)
    with pytest.raises(Unavailable, match="three"):
        project(library, "lite", dimensions)
    library.run("lite", "rebuild", 3, 4, 4)
    result = project(library, "lite", dimensions)
    assert len(result["points"]) == 3
    assert all(len(p["coordinates"]) == dimensions for p in result["points"])
    assert result is project(library, "lite", dimensions)
    library.run("lite", "rebuild", 4, 4, 4)
    assert project(library, "lite", dimensions)["total"] == 4
