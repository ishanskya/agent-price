import json
from secrets import token_hex
from threading import Event
from time import sleep
from uuid import uuid4

from fastapi.testclient import TestClient

from pricing_api.credentials import hash_password
from pricing_api.main import create_app
from pricing_api.routers.admin import get_jobs
from pricing_api.services.jobs import Jobs
from pricing_api.settings import Settings, get_settings
from retrieval.repository import save
from retrieval.service import Library


def test_admin_jobs(tmp_path, monkeypatch):
    app = create_app()
    auth = ("fixture", token_hex())
    settings = Settings(
        _env_file=None, admin_username=auth[0], admin_password_hash=hash_password(auth[1])
    )
    jobs = Jobs(Library(tmp_path))
    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_jobs] = lambda: jobs
    status = "/api/admin/status?dataset=lite"
    download = "/api/admin/download"
    rebuild = "/api/admin/rebuild"
    body = {"dataset": "lite"}
    headers = {"x-capstone-admin": "1", "origin": "http://testserver"}
    gate = Event()
    ready = Event()

    def run(*args, stage):
        stage("download")
        args[-1](1, 2)
        ready.set()
        gate.wait(4)
        raise RuntimeError("sensitive " + auth[1])

    monkeypatch.setattr(jobs.library, "run", run)
    with TestClient(app) as client:
        for path in (status, "/api/admin/jobs/" + str(uuid4())):
            assert client.get(path).status_code == 401
        for path in (download, rebuild):
            assert client.post(path, json=body).status_code == 401
            assert client.post(path, json=body, auth=auth).status_code == 403
            assert (
                client.post(
                    path, json=body, auth=auth, headers={**headers, "origin": "https://other.test"}
                ).status_code
                == 403
            )
        assert client.get(status, auth=("wrong", "wrong")).status_code == 401
        assert client.get(status, auth=auth).json()["rows"] == 0
        assert (
            client.post(rebuild, json={**body, "limit": 1}, auth=auth, headers=headers).status_code
            == 409
        )
        response = client.post(download, json=body, auth=auth, headers=headers)
        assert response.status_code == 202 and ready.wait(2)
        url = "/api/admin/jobs/" + response.json()["id"]
        assert client.get(url, auth=auth).json()["done"] == 1
        assert (
            client.post(download, json={"dataset": "full"}, auth=auth, headers=headers).status_code
            == 409
        )
        gate.set()
        for _ in range(100):
            result = client.get(url, auth=auth)
            if result.json()["state"] == "failed":
                break
            sleep(0.01)
        assert result.json()["state"] == "failed" and "sensitive" not in result.text
        contents = (jobs.folder / "events.jsonl").read_text()
        assert "sensitive" not in contents and auth[1] not in contents
        events = [json.loads(line) for line in contents.splitlines()]
        assert [e["event"] for e in events] == ["start", "stage", "progress", "failed"]
        assert all(e["job_id"] == response.json()["id"] for e in events)
        assert events[-1]["exception"] == "RuntimeError"
        assert events[-1]["stage"] == "download"
        assert events[-1]["frames"][-1]["function"] == "run"
        assert set(events[-1]["frames"][-1]) == {"file", "function", "line"}
        orphan = {**response.json(), "id": str(uuid4())}
        save(jobs.folder / (orphan["id"] + ".json"), orphan)
        assert (
            client.get("/api/admin/jobs/" + orphan["id"], auth=auth).json()["state"]
            == "interrupted"
        )
        monkeypatch.setattr(jobs.library, "status", lambda name: {"rows": 2})
        monkeypatch.setattr(jobs.library, "run", lambda *args, **kwargs: args[-1](2, 2))
        started = client.post(rebuild, json={**body, "limit": 2}, auth=auth, headers=headers)
        assert started.status_code == 202
        for _ in range(100):
            if jobs.latest("lite").state == "complete":
                break
            sleep(0.01)
        assert jobs.latest("lite").state == "complete"

        assert (
            json.loads((jobs.folder / "events.jsonl").read_text().splitlines()[-1])["event"]
            == "complete"
        )


def test_missing_encoder_diagnostic(tmp_path, monkeypatch):
    jobs = Jobs(Library(tmp_path))
    sentinel = token_hex()

    def missing(*args, stage):
        stage("model")
        raise ModuleNotFoundError(sentinel, name="sentence_transformers")

    monkeypatch.setattr(jobs.library, "run", missing)
    monkeypatch.setattr(jobs.library, "status", lambda name: {"rows": 32})
    jobs.start("lite", "rebuild", Settings(_env_file=None), 32)
    for _ in range(100):
        result = jobs.latest("lite")
        if result.state == "failed":
            break
        sleep(0.01)
    assert result.state == "failed" and "make retrieval-setup" in result.error
    assert result.limit == 32 and result.stage == "model"
    contents = (jobs.folder / "events.jsonl").read_text()
    assert sentinel not in contents and sentinel not in result.model_dump_json()
    assert "ModuleNotFoundError" in contents
