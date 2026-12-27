from pathlib import Path
from secrets import token_hex
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from pricing_api import admin_setup
from pricing_api.credentials import hash_password, verify_password
from pricing_api.main import create_app
from pricing_api.routers.admin import get_jobs
from pricing_api.services.jobs import Jobs
from pricing_api.settings import Settings, get_settings
from retrieval.service import Library


@pytest.fixture
def setup(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("sys.stdin.isatty", lambda: True)
    for key in ("PRICER_ADMIN_USERNAME", "PRICER_ADMIN_PASSWORD", "PRICER_ADMIN_PASSWORD_HASH"):
        monkeypatch.delenv(key, raising=False)

    def run(*entries):
        monkeypatch.setattr(admin_setup, "getpass", Mock(side_effect=entries))
        admin_setup.main()

    return run


def test_rotation_and_login(setup, tmp_path, capsys):
    path = Path(".env")
    legacy = token_hex()
    key = "PRICER_ADMIN_PASSWORD"
    path.write_text(f"PRICER_MODE=demo\nPRICER_ADMIN_USERNAME=previous\n{key}={legacy}\n")
    app = create_app()
    app.dependency_overrides[get_jobs] = lambda: Jobs(Library(tmp_path))
    app.dependency_overrides[get_settings] = lambda: Settings()
    url = "/api/admin/status?dataset=lite"
    with TestClient(app) as client:
        assert client.get(url, auth=("previous", legacy)).status_code == 503
        value = "abcdef"
        setup("operator", value, value)
        first = Settings().admin_password_hash.get_secret_value()
        setup("operator", value, value)
        encoded = Settings().admin_password_hash.get_secret_value()
        assert first != encoded and verify_password(encoded, value)
        contents = path.read_text()
        assert legacy not in contents and value not in contents and key + "=" not in contents
        assert "previous" not in contents and "PRICER_MODE=demo" in contents
        assert path.stat().st_mode & 0o777 == 0o600
        output = capsys.readouterr()
        assert all(s not in output.out + output.err for s in (value, encoded, first))
        assert client.get(url, auth=("operator", value)).status_code == 200
        assert client.get(url, auth=("operator", "abcde")).status_code == 401
        assert client.get(url, auth=("operator", "uvwxyz")).status_code == 401
        assert not verify_password(hash_password("abcde"), "abcde")
        assert not verify_password("invalid", value)


@pytest.mark.parametrize(
    ("entries", "message"),
    [
        (("operator", "abcde"), "at least 6"),
        (("operator", "abcdef", "fedcba"), "differ"),
        (("bad:name", "abcdef"), "colon"),
        (("${HOME}", "abcdef"), "expansion"),
        (("operator", "ábcdef"), "ASCII"),
    ],
)
def test_rejection_preserves_file(setup, entries, message):
    path = Path(".env")
    path.write_text("PRICER_MODE=demo\n")
    with pytest.raises(SystemExit, match=message):
        setup(*entries)
    assert path.read_text() == "PRICER_MODE=demo\n"


@pytest.mark.parametrize("value", ["123456", " a:b c", r"ab'\\cd", "######", "${HOME}"])
def test_password_roundtrip(setup, value):
    setup("operator", value, value)
    assert verify_password(Settings().admin_password_hash.get_secret_value(), value)
