from functools import cache
from typing import Literal

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

from llm import DEFAULT_PROMPT


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_prefix="PRICER_", extra="ignore", frozen=True
    )
    mode: Literal["demo", "modal"] = "demo"
    modal_app: str = "pricer-service"
    cleanup_model: str = ""
    cleanup_url: str = "http://127.0.0.1:11434/v1"
    cleanup_key: SecretStr = SecretStr("")

    preprocessor_model: str = ""
    preprocessor_base_url: str = ""
    preprocessor_key: SecretStr = SecretStr("")
    preprocessor_reasoning_effort: str = ""
    preprocessor_prompt: str = DEFAULT_PROMPT


@cache
def get_settings() -> Settings:
    return Settings()
