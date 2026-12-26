# CapStone · Day 1

Estimate the USD price of one described product. The default demo returns a fixed **$129** for every valid input so you can test the whole interface offline after installation.

## Local development

Use Python 3.11+, uv, Make and Node 24 with npm. From the repository root, run the following (skip the first line if Node 24 is already active).

```sh
nvm use 24
make setup
make check
make dev
```

Open [the app](http://localhost:5173) and choose a sample or enter a description. Vite proxies /api to [FastAPI](http://127.0.0.1:8000/docs). Stop both processes with Ctrl+C. Restart after changing .env.

| Command | Purpose |
| --- | --- |
| make setup | Run make sync and make install-ui, then create .env if absent |
| make sync | Install all uv workspace packages using uv.lock |
| make install-ui | Install the locked frontend with npm ci |
| make api / make ui | Start either server separately |
| make check | Run make lint, make test and make build |
| make deploy | Publish the GPU service to Modal, potentially incurring costs |

## Layout and request flow

There is one source root. Each directory under `src/backend/` owns a pyproject.toml and an importable Python package of the same name. The React entry point is `src/frontend/app/main.tsx`.

1. The UI reads GET /api/status for mode and cleanup availability.
2. POST /api/estimate accepts `{"description":"USB microphone","cleanup":false}`. The pricing_api package validates 1–4000 trimmed characters.
3. pricing_core optionally cleans the text and passes it to the selected provider. The response contains the description used, amount and currency. Invalid requests return 422, unavailable cleanup returns 400 and provider failures return 502.
4. In modal mode, `pricing_core.providers.modal_price` creates an `agents.SpecialistAgent` on the first estimate. Each API worker reuses one Modal `Pricer` handle for the configured app (default `pricer-service`). Each estimate calls the model in `pricing_service` afresh. Demo mode skips Modal entirely.

The `agents` workspace package provides a base `Agent` for named logs. The specialist logs initialization, calls and predicted amounts at INFO without logging listings. Failed lookups can retry on the next request. Provider failures never fall back to demo prices.

The entry point remains `pricing_api.main:app`. The app factory calls cached `pricing_api.settings.get_settings` before registering the pricing and status routers under `/api`. Invalid settings prevent startup. Each worker reuses its immutable settings through FastAPI dependencies. Restart the API after editing `.env`. Request and response models live in `pricing_api.schemas`, while `pricing_core.Estimate` stays independent of FastAPI.

For offline tests, override `pricing_api.settings.get_settings` or `pricing_api.dependencies.get_price_provider` through FastAPI's `app.dependency_overrides` or inject a fake Pricer resolver with `SpecialistAgent(resolve=...)`. The tests mock Modal and the cleanup endpoint.

## Optional providers

**Cleanup** is optional and disabled in the example configuration. Run `make sync` after upgrading and restart the API after changing the ignored root `.env`. For a locally installed Ollama model use

```dotenv
PRICER_PREPROCESSOR_MODEL=ollama_chat/llama3.2
PRICER_PREPROCESSOR_BASE_URL=http://127.0.0.1:11434
```

The new model setting takes precedence. Use a LiteLLM provider prefix. Native Ollama uses the server root (a trailing `/v1` is removed). Set `PRICER_PREPROCESSOR_KEY` only if required and `PRICER_PREPROCESSOR_REASONING_EFFORT` only for models supporting it. Leave both unset for local Ollama. With no new model, existing `PRICER_CLEANUP_MODEL`, `PRICER_CLEANUP_URL` and `PRICER_CLEANUP_KEY` still select an OpenAI-compatible endpoint such as Ollama's `/v1`. A checked cleanup option sends the listing to that provider even in demo mode. Remote providers may charge fees.

Each worker builds a reusable `llm.Preprocessor` on the first estimate requesting cleanup. Status checks and estimates without cleanup skip construction. Its default system prompt requests Title, Category, Brand, Description and Details from stated facts, excluding prices and part numbers. Override it with `PRICER_PREPROCESSOR_PROMPT` for the new model. Review the returned description because model output can vary. Tests can inject `LLMClient(..., complete=fake)`. The thread-safe `client.usage.snapshot()` counts responses and reported tokens per process. Costs use LiteLLM response metadata. Missing cost makes the total unknown while retaining the known subtotal. These estimates reset on restart and exclude Modal charges.

**Live pricing** sends descriptions to Modal and can incur GPU charges. Authenticate the local Modal client with `.venv/bin/modal setup`. For an existing compatible deployment set PRICER_MODAL_APP to its name and PRICER_MODE to modal. It must expose Pricer.price(description) returning a positive USD number.

To host your own service, obtain access to meta-llama/Llama-3.2-3B and create a Modal secret named huggingface-secret containing HF_TOKEN with read access. Choose a unique PRICER_MODAL_APP to avoid replacing another deployment. Run `make deploy` only when ready to publish, then enable modal mode and restart the API. The T4 container loads the pinned ed-donner adapter in 4-bit mode, uses the hf-hub-cache volume and scales to zero. Cold starts can take several minutes.

Keep the local API on loopback. It has no authentication or spending controls. Never put credentials in frontend settings or .env.example.
