from unittest.mock import Mock

import modal
import pytest
from fastapi.testclient import TestClient

from agents import SpecialistAgent
from pricing_api import main
from pricing_api.dependencies import get_price_provider
from pricing_api.settings import Settings, get_settings
from pricing_core import estimate, providers
from pricing_service.app import parse_price


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setitem(
        main.app.dependency_overrides,
        get_settings,
        lambda: Settings(_env_file=None, preprocessor_model="", mode="demo", cleanup_model=""),
    )
    providers._specialist.cache_clear()
    with TestClient(main.app) as session:
        yield session
    providers._specialist.cache_clear()


def test_demo(client, monkeypatch):
    lookup = Mock()
    monkeypatch.setattr(modal.Cls, "from_name", lookup)
    assert client.get("/api/status").json() == {"mode": "demo", "cleanup": False}
    assert client.post("/api/estimate", json={"description": " mic "}).json() == {
        "description": "mic",
        "amount": 129,
        "currency": "USD",
    }
    assert (
        client.post("/api/estimate", json={"description": "mic", "cleanup": True}).status_code
        == 400
    )
    lookup.assert_not_called()


@pytest.mark.parametrize("description", ["  ", "x" * 4001, None])
def test_validation(client, description):
    assert client.post("/api/estimate", json={"description": description}).status_code == 422


def test_remote_flow(client, monkeypatch):
    monkeypatch.setitem(
        main.app.dependency_overrides,
        get_settings,
        lambda: Settings(
            _env_file=None,
            preprocessor_model="",
            mode="modal",
            modal_app="test",
            cleanup_model="local",
            cleanup_url="http://test/v1",
            cleanup_key="",
        ),
    )
    post = Mock()
    post.return_value = {"choices": [{"message": {"content": "Title: USB mic"}}]}
    monkeypatch.setattr("llm.client.completion", post)
    lookup = Mock()
    monkeypatch.setattr(modal.Cls, "from_name", lookup)
    remote = lookup.return_value.return_value.price.remote
    remote.return_value = 89
    response = client.post("/api/estimate", json={"description": "mic", "cleanup": True})
    assert response.json()["amount"] == 89
    assert post.call_args.kwargs["messages"][-1]["content"] == "mic"
    assert post.call_args.kwargs["model"] == "openai/local"
    assert post.call_args.kwargs["api_base"] == "http://test/v1"
    remote.assert_called_once_with("Title: USB mic")
    remote.side_effect = RuntimeError("private")
    failed = client.post("/api/estimate", json={"description": "mic"})
    assert failed.status_code == 502 and "private" not in failed.text
    post.assert_called_once()
    lookup.assert_called_once_with("test", "Pricer")
    lookup.return_value.assert_called_once_with()
    assert remote.call_count == 2


@pytest.mark.parametrize("amount", [0, -1, float("nan"), float("inf"), True])
def test_bad_price(amount):
    with pytest.raises(ValueError):
        estimate("mic", lambda _: amount)


def test_generation():
    assert parse_price(" $1,234.50 USD") == 1234.5
    for invalid in ["no price", "-42", "0"]:
        with pytest.raises(ValueError):
            parse_price(invalid)


def test_specialist(caplog):
    caplog.set_level("INFO", logger="agents.specialist_agent")
    resolve = Mock()
    remote = resolve.return_value.price.remote
    remote.side_effect = [45.25, 60.0]
    agent = SpecialistAgent(resolve=resolve)
    assert agent.price("private listing") == 45.25
    assert agent.price("second listing") == 60.0
    resolve.assert_called_once_with("pricer-service")
    assert "private listing" not in caplog.text
    assert "[Specialist Agent] Initializing" in caplog.text
    assert caplog.text.count("[Specialist Agent] Calling") == 2
    assert "[Specialist Agent] Predicted $45.25" in caplog.text


def test_lookup_failure_retries(client, monkeypatch):
    monkeypatch.setitem(
        main.app.dependency_overrides,
        get_settings,
        lambda: Settings(_env_file=None, mode="modal", cleanup_model="", preprocessor_model=""),
    )
    factory = Mock()
    factory.return_value.price.remote.return_value = 42.0
    lookup = Mock(side_effect=[RuntimeError("private"), factory])
    monkeypatch.setattr(modal.Cls, "from_name", lookup)
    failed = client.post("/api/estimate", json={"description": "mic"})
    assert failed.status_code == 502 and "private" not in failed.text
    assert client.post("/api/estimate", json={"description": "mic"}).json()["amount"] == 42.0


def test_injected_price_provider(client, monkeypatch):
    price = Mock(return_value=23.5)
    monkeypatch.setitem(main.app.dependency_overrides, get_price_provider, lambda: price)
    response = client.post("/api/estimate", json={"description": " mic "})
    assert response.json()["amount"] == 23.5
    price.assert_called_once_with("mic")
