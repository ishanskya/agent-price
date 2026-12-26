import logging
import os
from collections.abc import Callable
from typing import Any

from llm.usage import UsageTracker


def completion(**kwargs):
    # Use bundled pricing data, even when the only endpoint is local.
    os.environ.setdefault("LITELLM_LOCAL_MODEL_COST_MAP", "True")
    import litellm

    return litellm.completion(**kwargs)


class LLMClient:
    def __init__(
        self,
        model: str,
        *,
        base_url: str = "",
        api_key: str = "",
        reasoning_effort: str = "",
        complete: Callable[..., Any] | None = None,
    ):
        self._complete = complete or completion
        self.usage = UsageTracker()
        self._options = {"model": model}
        if model.startswith(("ollama/", "ollama_chat/")):
            self._options["temperature"] = 0
            base_url = (base_url or "http://127.0.0.1:11434").rstrip("/").removesuffix("/v1")
        if base_url:
            self._options["api_base"] = base_url
        if api_key:
            self._options["api_key"] = api_key
        if reasoning_effort:
            self._options["reasoning_effort"] = reasoning_effort

    def chat(self, messages: list[dict[str, str]]) -> str:
        response = self._complete(messages=messages, timeout=60, num_retries=0, **self._options)
        usage = response.get("usage") or {}
        metadata = getattr(response, "_hidden_params", {}) or {}
        self.usage.record(
            usage.get("prompt_tokens"),
            usage.get("completion_tokens"),
            metadata.get("response_cost"),
        )
        logging.getLogger(__name__).info("LLM completion received")
        content = response["choices"][0]["message"]["content"]
        if not isinstance(content, str) or not content.strip():
            raise ValueError("Empty completion")
        return content.strip()
