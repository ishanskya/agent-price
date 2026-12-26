from llm import LLMClient, Preprocessor


def legacy_preprocessor(model: str, url: str, key: str) -> Preprocessor:
    # OpenAI-compatible servers require the SDK to receive a nonempty key.
    return Preprocessor(LLMClient(f"openai/{model}", base_url=url, api_key=key or "local"))


def clean(description: str, *, model: str, url: str, key: str) -> str:
    return legacy_preprocessor(model, url, key).preprocess(description)
