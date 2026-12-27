from secrets import token_hex
from threading import Event
from time import sleep
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from deals.store import RateLimited, Store
from deals.workflows import Busy, Lease
from pricing_api import admin_setup, dependencies
from pricing_api.main import create_app
from pricing_api.settings import Settings, get_settings


def test_two_admins(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("sys.stdin.isatty", lambda: True)
    url = f"sqlite:///{tmp_path}/users.db"
    monkeypatch.setenv("PRICER_DATABASE_URL", url)
    users = [("alice", token_hex()), ("bob", token_hex())]
    for user, password in users:
        monkeypatch.setattr(admin_setup, "getpass", Mock(side_effect=[user, password, password]))
        admin_setup.main(add=True)
    assert not (tmp_path / ".env").exists()
    store = Store(url=url)
    assert store.account(user).digest.startswith("$argon2id$")
    monkeypatch.setattr(admin_setup, "getpass", Mock(side_effect=[user, password, password]))
    with pytest.raises(SystemExit, match="already exists"):
        admin_setup.main(add=True)
    app = create_app()
    app.dependency_overrides[get_settings] = lambda: Settings(_env_file=None)
    gate = Event()

    def work(*args):
        gate.wait(5)
        raise ValueError("private")

    def planner():
        obj = Mock()
        obj.plan.side_effect = work
        return obj

    app.dependency_overrides[dependencies.get_planner] = planner
    base = "/api/admin/planner/"
    with TestClient(app, headers={"x-capstone-admin": "1"}) as api:

        def latest(auth):
            return api.get(base + "latest", auth=auth)

        def launch(auth):
            return api.post(base + "start", auth=auth, json={"source_ids": [1]})

        try:
            assert latest(("alice", users[1][1])).status_code == 401
            first = launch(users[0]).json()["id"]
            assert latest(users[1]).json() is None
            assert launch(users[0]).status_code == 409
            second = launch(users[1]).json()["id"]
            assert first != second
            assert latest(users[0]).json()["id"] == first
            assert latest(users[1]).json()["id"] == second
        finally:
            gate.set()
        for auth in users:
            for _ in range(30):
                if latest(auth).json()["state"] == "failed":
                    break
                sleep(0.02)
            assert latest(auth).json()["state"] == "failed"
    assert not list(tmp_path.rglob("*.planner.json"))


def test_independent_connections_share_writer_and_cooldowns(tmp_path):
    a, b = [Store(tmp_path / "demo.db") for _ in range(2)]
    a.reserve_scan("alice")
    b.reserve_scan("bob")
    with pytest.raises(RateLimited):
        b.reserve_scan("alice")
    lease = Lease(a, "library")
    try:
        with pytest.raises(Busy):
            Lease(b, "library")
    finally:
        lease.release()
    Lease(b, "library").release()
