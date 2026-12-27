from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from pricing_api import dependencies
from pricing_api.main import create_app
from pricing_api.settings import Settings, get_settings


def test_invalid_settings_fail_at_creation(monkeypatch):
    get_settings.cache_clear()
    monkeypatch.setenv("PRICER_MODE", "invalid")
    with pytest.raises(ValidationError, match="mode"):
        create_app()
    assert get_settings.cache_info().currsize == 0


def test_cached_settings_and_lazy_cleanup(monkeypatch):
    app = create_app()
    assert get_settings() is get_settings()
    settings = Settings(_env_file=None, mode="demo", preprocessor_model="openai/mock")
    app.dependency_overrides[get_settings] = lambda: settings
    factory = Mock()
    factory.return_value.preprocess.return_value = "cleaned"
    monkeypatch.setattr(dependencies, "Preprocessor", factory)
    dependencies._build_preprocessor.cache_clear()
    try:
        with TestClient(app) as client:
            assert client.get("/api/status").json() == {"mode": "demo", "cleanup": True}
            assert client.post("/api/estimate", json={"description": "mic"}).status_code == 200
            factory.assert_not_called()
            for _ in range(2):
                response = client.post(
                    "/api/estimate", json={"description": "mic", "cleanup": True}
                )
                assert response.json() == {
                    "description": "cleaned",
                    "amount": 129,
                    "currency": "USD",
                }
            factory.assert_called_once()
            assert factory.return_value.preprocess.call_count == 2
    finally:
        dependencies._build_preprocessor.cache_clear()


def test_schema_contract():
    schema = create_app().openapi()
    assert set(schema["paths"]) == {
        "/api/status",
        "/api/estimate",
        "/api/estimate/frontier",
        "/api/estimate/ensemble",
        "/api/pricing/options",
        "/api/admin/status",
        "/api/deals/categories",
        "/api/deals/scan",
        "/api/admin/feeds",
        "/api/admin/feeds/{feed_id}",
        "/api/admin/deals",
        "/api/admin/deals/notify",
        "/api/admin/planner/run",
        "/api/admin/planner/latest",
        "/api/admin/planner/start",
        "/api/admin/download",
        "/api/admin/projection",
        "/api/admin/rebuild",
        "/api/admin/jobs/{uid}",
    }
    assert {"EstimateRequest", "EstimateResponse", "StatusResponse"} <= schema["components"][
        "schemas"
    ].keys()
