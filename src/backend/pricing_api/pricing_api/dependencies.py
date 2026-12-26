from collections.abc import Callable
from functools import lru_cache, partial
from threading import Lock
from typing import Annotated

from fastapi import Depends

from llm import LLMClient, Preprocessor
from pricing_api.settings import Settings, get_settings
from pricing_core import modal_price
from pricing_core.cleanup import legacy_preprocessor

SettingsDep = Annotated[Settings, Depends(get_settings)]


def demo_price(_: str) -> float:
    return 129.0


def get_price_provider(settings: SettingsDep) -> Callable[[str], float]:
    if settings.mode == "modal":
        return partial(modal_price, settings.modal_app)
    return demo_price


def cleanup_available(settings: Settings) -> bool:
    return bool(settings.preprocessor_model or settings.cleanup_model)


_init_lock = Lock()


@lru_cache(maxsize=1)
def _build_preprocessor(settings: Settings) -> Preprocessor:
    if settings.preprocessor_model:
        client = LLMClient(
            settings.preprocessor_model,
            base_url=settings.preprocessor_base_url,
            api_key=settings.preprocessor_key.get_secret_value(),
            reasoning_effort=settings.preprocessor_reasoning_effort,
        )
        return Preprocessor(client, settings.preprocessor_prompt)
    return legacy_preprocessor(
        settings.cleanup_model, settings.cleanup_url, settings.cleanup_key.get_secret_value()
    )


def get_preprocessor(settings: Settings) -> Preprocessor | None:
    if not cleanup_available(settings):
        return None
    # Serialize initial construction only, never provider calls.
    with _init_lock:
        return _build_preprocessor(settings)
