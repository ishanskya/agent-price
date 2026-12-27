from functools import cache
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

from llm import DEFAULT_PROMPT


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_prefix="PRICER_", extra="ignore", frozen=True
    )
    database_url: SecretStr = SecretStr("")
    admin_username: SecretStr = SecretStr("")
    admin_password_hash: SecretStr = SecretStr("")
    retrieval_limit: int = Field(default=10000, validation_alias="RETRIEVAL_LIMIT", gt=0)
    retrieval_batch: int = Field(default=256, validation_alias="RETRIEVAL_BATCH", gt=0, le=4096)
    encode_batch: int = Field(default=32, validation_alias="RETRIEVAL_ENCODE_BATCH", gt=0, le=1024)
    mode: Literal["demo", "modal"] = "demo"
    modal_app: str = "pricer-service"
    pushover_token: SecretStr = SecretStr("")
    pushover_user: SecretStr = SecretStr("")
    frontier_enabled: bool = False
    frontier_model: str = "openai/gpt-5.1"
    frontier_key: SecretStr = SecretStr("")
    frontier_dataset: Literal["lite", "full"] = "lite"
    frontier_reasoning_effort: str = "none"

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
