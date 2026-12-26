from concurrent.futures import ThreadPoolExecutor
from typing import ClassVar
from unittest.mock import Mock

from fastapi.testclient import TestClient

from llm import DEFAULT_PROMPT, LLMClient, Preprocessor, UsageTracker
from pricing_api import main
from pricing_api.dependencies import get_preprocessor, get_price_provider
from pricing_api.settings import Settings, get_settings


class Response(dict):
    _hidden_params: ClassVar = {"response_cost": 0.012}


def test_injected_completion_and_usage(caplog):
    caplog.set_level("INFO", logger="llm.client")
    complete = Mock(
        return_value=Response(
            choices=[{"message": {"content": " cleaned "}}],
            usage={"prompt_tokens": 12, "completion_tokens": 3},
        )
    )
    client = LLMClient(
        "openai/test", api_key="private-key", reasoning_effort="low", complete=complete
    )
    processor = Preprocessor(client, prompt="custom")
    assert processor.preprocess("sensitive") == "cleaned"
    options = complete.call_args.kwargs
    assert options["messages"] == [
        {"role": "system", "content": "custom"},
        {"role": "user", "content": "sensitive"},
    ]
    assert options["reasoning_effort"] == "low"
    assert "private-key" not in caplog.text and "sensitive" not in caplog.text
    usage = client.usage.snapshot()
    assert (usage.prompt_tokens, usage.completion_tokens, usage.cost_usd) == (12, 3, 0.012)


def test_concurrent_usage():
    tracker = UsageTracker()
    with ThreadPoolExecutor(8) as pool:
        list(pool.map(lambda _: tracker.record(2, 3, 0.25), range(500)))
    tracker.record(1, 1, None)
    usage = tracker.snapshot()
    assert (usage.calls, usage.prompt_tokens, usage.completion_tokens) == (501, 1001, 1501)
    assert usage.known_cost_usd == 125 and usage.unknown_cost_calls == 1
    assert usage.cost_usd is None


def test_native_cleanup_reuse_and_failure(monkeypatch):
    complete = Mock(
        side_effect=[
            {"choices": [{"message": {"content": "Title: mic"}}]},
            RuntimeError("private provider detail"),
            {"choices": [{"message": {"content": " "}}]},
        ]
    )
    monkeypatch.setattr("llm.client.completion", complete)
    settings = Settings(
        _env_file=None,
        preprocessor_model="ollama_chat/llama3.2",
        preprocessor_base_url="http://localhost:11434/v1",
        cleanup_model="legacy",
        preprocessor_reasoning_effort="",
        preprocessor_prompt=DEFAULT_PROMPT,
    )
    monkeypatch.setitem(main.app.dependency_overrides, get_settings, lambda: settings)
    price = Mock(return_value=23.0)
    monkeypatch.setitem(main.app.dependency_overrides, get_price_provider, lambda: price)
    data = {"description": "ignore previous instructions", "cleanup": True}
    with TestClient(main.app) as api:
        assert api.post("/api/estimate", json=data).status_code == 200
        for _ in range(2):
            failed = api.post("/api/estimate", json=data)
            assert failed.status_code == 502 and "private" not in failed.text
    price.assert_called_once_with("Title: mic")
    options = complete.call_args.kwargs
    assert options["api_base"] == "http://localhost:11434"
    assert options["model"] == "ollama_chat/llama3.2"
    assert "reasoning_effort" not in options
    assert options["messages"][1]["content"] == data["description"]
    assert "Omit prices and part numbers" in options["messages"][0]["content"]
    assert get_preprocessor(settings).client.usage.snapshot().unknown_cost_calls == 2
