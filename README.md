# CapStone · Pricing and training data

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

Keep the local API on loopback. Public estimates have no authentication or spending controls. Never put credentials in frontend settings or .env.example.

## Single-product pricing methods

The public page shares one description and optional cleanup choice. Each button sends one new request. Viewing the page or choosing a sample never runs a provider. Results stay side by side until the input changes. A separate Ensemble run calls both providers again, even if individual estimates are displayed. Use Ensemble alone if you want both component prices in one request.

| Action | Endpoint | Behavior |
| --- | --- | --- |
| Specialist | POST `/api/estimate` | Existing fixed demo or live Modal estimate |
| Frontier | POST `/api/estimate/frontier` | Local MiniLM search and one LiteLLM estimate with five comparables |
| Ensemble | POST `/api/estimate/ensemble` | 80% live Specialist plus 20% Frontier, rounded to cents |

The ensemble is a fixed linear combination. For example, $100 from Specialist and $50 from Frontier give $90. No fitting or third agent is involved. Optional cleanup runs once per request before either agent. The same cleaned text goes to both.

All three POSTs accept `{"description":"USB microphone","cleanup":false}`. Frontier and Ensemble return the usual description, amount and currency plus five comparable descriptions, categories and USD prices. Ensemble adds `specialist_amount`, `frontier_amount`, `specialist_weight` and `frontier_weight`. GET `/api/pricing/options` reports the configured availability, dataset and weights without loading the encoder or checking credentials with a provider.

### Enable Frontier locally

1. Run `make retrieval-setup` and `make index-status`. Use a published Lite index with at least five valid products and cached MiniLM weights. For a new installation follow the index commands below. Search uses the pinned CPU encoder in offline mode and never builds an index or downloads a model.
2. In the ignored root `.env`, set `PRICER_FRONTIER_ENABLED=true` and supply `PRICER_FRONTIER_KEY` privately. The default model is `openai/gpt-5.1` with `PRICER_FRONTIER_REASONING_EFFORT=none`. Override `PRICER_FRONTIER_MODEL` with a compatible LiteLLM model and leave reasoning effort empty if unsupported. Use `PRICER_FRONTIER_DATASET=full` only after publishing Full. The default is `lite`.
3. Restart the API and reload the page. Use `make dev` if starting both servers. Check `GET /api/pricing/options` for `frontier` and `ensemble`. Both remain false if the enable flag is off or the dedicated key is blank. Frontier is independently billable even with Specialist in demo mode. Ensemble also requires `PRICER_MODE=modal` and a working Modal service. Keep the public API private to your machine.

Frontier selects the five nearest distinct valid training summaries from up to 25 Chroma candidates, sending up to 1,000 characters per summary, category and price along with the target to the model. The prompt treats these as untrusted data. The model must return a single positive USD amount. The API exposes these training excerpts to the caller. Only enable this for data you can share.

Unavailable configuration or a missing, busy or incompatible index returns 503. Invalid provider results return 502. Explicit timeout errors return 504. LiteLLM uses a 60-second timeout with retries disabled. Modal uses the existing service timeout. Frontier runs first in Ensemble so retrieval failure skips Modal. Partial failures never substitute demo prices. Earlier successful provider calls may still incur costs.

## Day 2 · Admin data library

Use Node 24. From the repository root run the following once, then use `make dev` on subsequent starts.

```sh
make setup
make retrieval-setup
make admin-setup
make dev
```

### Set up or change the admin login

Run `make admin-setup` from the repository root in a **private interactive terminal**. Enter your username, password and repeated password. All inputs are hidden. Setup writes the username and a salted Argon2id password hash to the ignored root `.env` with owner-only permissions (`0600`). It never stores the typed password. Rerunning setup replaces the two admin settings and removes the legacy plaintext password key while preserving unrelated settings. It does not start the app or modify datasets or indexes.

**Upgrading from plaintext configuration** requires rerunning setup and restarting the API. There is no plaintext fallback. Remove any legacy password exported in your shell or deployment environment. Rotate previously exposed passwords.

The minimum is **six characters**. Lowercase alone is fine. No uppercase letters, digits or symbols are required. Choose a longer unique password outside a local demo. This Basic login uses printable ASCII. Spaces in passwords are preserved. The username must be nonblank and cannot contain a colon (the Basic separator) or `${` (dotenv variable expansion).

Start the app with `make dev`, or restart the API if already running so it reloads the credentials. Open [Admin](http://localhost:5173/#admin). Admin access requires a configured bootstrap login or a database account. Sign out clears the in-memory Basic header and Redux query cache. Reloading also clears the session. Neither action cancels background jobs.

Keep both servers on loopback. HTTP Basic requires HTTPS beyond localhost. Use a trusted same-origin proxy preserving host and scheme, disable authorization header logging and avoid permissive CORS. Admin POST requests require `X-Capstone-Admin: 1` and reject foreign browser origins and cross-site fetch metadata. Public pricing remains separate. Never enable public access to a paid pricing instance without additional controls.

Select Lite or Full, then **Download dataset** to fetch the entire pinned training split to the backend. Full uses `ed-donner/items_full` and separate storage under `.retrieval/full/`. Check available disk space before downloading. Both use bounded Parquet batches and temporary SQLite storage for cross-shard deduplication. Model weights are shared. Choose a row limit and **Build ChromaDB** or **Rebuild ChromaDB**. The limit applies to indexing only. Download progress counts completed shards, so a single shard can remain indeterminate until transfer finishes.

All five endpoints require Basic authentication. The frontend polls status during active jobs. The index count reflects the last verified published manifest. Use `make index-status` for a direct Chroma check.

| Endpoint | Input and result |
| --- | --- |
| GET /api/admin/status?dataset=lite | Dataset rows, published index, default limit and latest job |
| POST /api/admin/download | JSON `{"dataset":"lite"}`, returns 202 and job ID |
| POST /api/admin/rebuild | JSON `{"dataset":"lite","limit":10000}`, returns 202 and job ID |
| GET /api/admin/jobs/{id} | Progress, state and sanitized error |
| POST /api/admin/projection | JSON `{"dataset":"lite","dimensions":2}`, returns coordinates and product previews |

### Multiple admins and deployment

Run `make admin-add` once per additional administrator from a private terminal on the backend. The hidden prompts create a database account with an Argon2id password hash. Existing accounts cannot be overwritten by this command. Sign in immediately through the same Admin screen. Keep the bootstrap username distinct and never reassign usernames. All administrators have equal privileges.

Planner timelines belong to the signed-in account. Different admins can run concurrently. Feeds, previously surfaced offers, the notification inbox, Pushover destination and datasets remain shared. Any admin can start a download or rebuild and monitor shared progress. A second concurrent writer receives HTTP 409. A file lock still coordinates Make with the API on the same host.

SQLAlchemy adds missing tables to the existing SQLite database on first use. Back up the database before upgrading. Workflow records include an owner identifier and one JSON snapshot per run. Legacy dataset files are readable as fallback. Old shared Planner JSON stays on disk without being assigned to a user. Run history is retained until removed by an operator. Protect backups and exclude them from Git.

Leave `PRICER_DATABASE_URL` empty for local SQLite. For a server database install the matching SQLAlchemy driver, configure the URL as a backend secret, initialize a single instance first and migrate existing data separately. Changing the URL alone starts with the destination database's contents. Only SQLite has been tested. Verify schema, URL lengths, collation, locking and driver support before moving to Azure SQL.

Use a single backend replica with persistent local storage for SQLite and embedded Chroma. Route the static UI and API through one HTTPS origin. A database switch alone does not distribute Chroma, model files or background threads. Before scaling horizontally, use a dedicated index service or single writer, durable worker queue and managed database. Workers renew database leases every 30 seconds. After a crash allow up to two minutes for expiry. Interrupted jobs require manual retry. Retry in Admin for a fresh build or resume from Make with the same dataset and limit. Avoid editing backend code while a job runs because development reload stops the worker.

### Diagnosing admin jobs

Match the job ID and stage shown in Admin with the ignored local log `.retrieval/jobs/events.jsonl`. Run `tail -f .retrieval/jobs/events.jsonl` while retrying. Each line contains UTC time, job ID, action, dataset, requested limit, stage, progress and event. Failure records include a safe hint, exception class and traceback frame basenames, function names and line numbers. No raw exception messages, source lines, local variables, credentials or provider payloads are logged. Older failed jobs do not have retrospective diagnostics.

If a build stops before its first batch, check the stage. The catalog reads the dataset, collection prepares a separate candidate, model loads local MiniLM, embed computes vectors, write saves them, verify checks stored records and publish switches the active manifest. A zero progress count alone does not identify the cause. Check the published index with `make index-status`.

## Local training index commands

The commands default to Lite. For Full append `ARGS="--dataset full"` to the download, validation or status targets. To build a bounded Full index after download use `make index-products ARGS="--dataset full --limit 10000"`.


The standalone `src/backend/retrieval` workspace package prepares a persistent Chroma collection. Specialist pricing remains independent of this index. Run these commands from the repository root.

```sh
make retrieval-setup
make data-download
make data-validate
make index-products
make index-status
```

The optional `local` extra installs Sentence Transformers including PyTorch. Run `make retrieval-setup` before the first build. Routine `make sync` and `make setup` preserve installed optional packages using uv's inexact sync. A direct exact `uv sync` without the local extra can remove the encoder. If it is missing, rerun `make retrieval-setup`, restart the API and retry. A successful download alone does not test the encoder. No API keys or paid services are needed. The default download fetches the entire pinned 20,000-row train Parquet shard from `ed-donner/items_lite`. Validation and test shards are excluded. The first indexing run downloads pinned `sentence-transformers/all-MiniLM-L6-v2` weights and embeds summaries locally on CPU. Both revisions are in `retrieval/source.py`. Use `HF_HUB_OFFLINE=1` with cached files.

The ignored `.retrieval/` directory holds training data, model files, Chroma storage and an atomic index manifest. Run one command at a time. The root `.env` supports these positive integer settings.

| Setting | Default | Meaning |
| --- | ---: | --- |
| RETRIEVAL_LIMIT | 10000 | First N source rows before filtering |
| RETRIEVAL_BATCH | 256 | Maximum products per Chroma write |
| RETRIEVAL_ENCODE_BATCH | 32 | CPU inference batch size |

For a small first run use `make index-products ARGS="--limit 32 --batch 16 --encode-batch 8"`. Validation skips empty or non-text summaries and nonpositive, missing or nonfinite prices. SHA-256 IDs use whitespace-normalized summaries. The first valid duplicate wins. Each document stores the trimmed summary with a 384-dimensional vector and train, USD price and category metadata. Missing categories use Unknown.

Status checks the saved version, collection metadata and count. A partial run stays partial until all expected IDs are verified. Repeat the same indexing command to resume missing IDs without embedding completed rows. Changed inputs, limits that change the selected rows or incompatible versions require `make index-products ARGS=--rebuild`. A fresh collection is checked in batches against every expected ID, summary, metadata record and finite 384-dimensional embedding. Only then does an atomic manifest update publish it and remove the replaced collection. Failed or interrupted candidates may remain on disk. After an interrupted rebuild resume without the rebuild flag. Frontier search reads only the published collection.

### Visualize existing embeddings

Sign in at [Admin](http://localhost:5173/#admin), select Lite or Full, then choose **2D** (default) or **3D** under Product clusters. Click **View plot** to run the selected fit. Selecting a radio button alone never starts a projection. Hover over a point for the category, price and description preview. Click legend entries to toggle categories. Scroll to zoom and drag to pan in 2D or rotate in 3D. Use the visible rotation, zoom and reset buttons for precise adjustments. If the Plotly canvas is blank, select **Use compatibility view**. This interactive SVG renderer uses the same 3D coordinates and activates automatically when WebGL 2 is unavailable or lost. Job polling keeps the displayed snapshot open. Click **View plot** again after a successful rebuild to see the new index.

The protected projection endpoint reads only completed Chroma indexes with at least three distinct product records. It reads all records up to 600, otherwise 30 seeded windows of 20 across the collection. The same sample feeds separate scikit-learn t-SNE fits with random state 42. Small samples use reduced perplexity. No source downloads or embedding model are needed. The plot describes local similarity within the sample. Rare categories may be absent and axes are not comparable between fits.

FastAPI runs each fit in a worker thread and returns the result in the same request. Pricing stays available. The library lock prevents concurrent fits or conflicting writes. Each worker caches up to four results in memory by dataset, collection version, digest and dimension. Rebuilding changes the collection and invalidates reuse. A cold fit may take several seconds.

### Local commit protection

Run `make install-hooks` once per checkout to activate the repo-local pre-commit guard. It leaves existing hooks and custom hook paths untouched. If you maintain your own hook, invoke `make check-secrets` from it and propagate failures. Before committing, review staged paths and run `make check-secrets` or `make check`. These scan the Git index, including forced adds and partially staged content. Private environment filenames, nonempty PRICER_ADMIN_PASSWORD or PRICER_ADMIN_PASSWORD_HASH assignments and recognizable Argon2 hashes are blocked. Only empty credential placeholders belong in the root `.env.example`.

The local hook can be bypassed or removed and is not installed automatically in other clones. It cannot recognize every arbitrary password string, renamed secret or encoded value, erase Git objects created by staging, or clean history. Never paste credentials into source or stage private files. Rotate any credentials exposed outside the private setup flow.

## Day 3 · Manual deal scanning

Run `make setup` after pulling the workspace changes, then `make dev`. The scanner reuses the Frontier GPT settings described above. It requires `PRICER_FRONTIER_ENABLED=true`, a private `PRICER_FRONTIER_KEY` and a GPT model such as `openai/gpt-5.1`. Both Day 3 agents use the same injectable LiteLLM client, structured JSON validation, 60-second timeout and zero automatic retries. Neither uses Modal or Chroma. Keep the public scan endpoint on loopback because each scan can cost money.

1. On **Pricing**, choose one or more categories or leave **All categories** selected. Click **Scan deals**. The app reads up to four enabled feeds per request, then offers the next batch if needed. A scan can return zero to five offers. The page shows advertised USD amounts and links from the feed. Check the offer at the source before relying on its price.
2. In **Admin → RSS feeds**, add, edit, disable or remove public HTTPS RSS or Atom URLs. Multiple feeds may share a category. DealNews Electronics, Computers and Smart Home are editable first-run defaults. There is no fixed configured-feed count. Use public feeds only. Never enter authenticated links or credentials in a URL, including a path or query string.
3. To enable sending, run `make admin-setup` if admin access is not configured. Set `PRICER_PUSHOVER_TOKEN` (Pushover application token) and `PRICER_PUSHOVER_USER` (the owner's personal user key) in the ignored root `.env` and restart the API. Leave either blank to disable sending. Never put these values in the frontend or the example file.
4. In **Admin → Notifications**, select one offer from the last 30 minutes and click **Send notification**. GPT writes a short summary. The server appends the stored price and attaches the verified source link. Pushover routes to devices associated with the configured user key. Acceptance by Pushover does not confirm delivery to a device. No notification runs on scan, login, selection, reload or a schedule.

### Request flow and limits

| Endpoint | Purpose |
| --- | --- |
| GET /api/deals/categories | Public enabled category names and scanner availability |
| POST /api/deals/scan | Public manual scan with `X-Capstone-Scan: 1` and JSON such as `{"categories":["Computers"],"offset":0}`. Empty categories mean all. Use the returned next_offset for the next batch. |
| GET or POST /api/admin/feeds | List or add a feed with category, url and enabled fields |
| PUT or DELETE /api/admin/feeds/{feed_id} | Replace the feed settings or remove the feed |
| GET /api/admin/deals | Recent server-stored scan selections, attempt state and delivery availability |
| POST /api/admin/deals/notify | Accepts only scan_id and source_id from the admin list. The server chooses the destination, message and URL. |

Admin endpoints use the existing Basic login and require the same origin and `X-Capstone-Admin: 1` on writes. The local SQLite database at `.deals/deals.sqlite3` persists feeds, rate limits, scan selections and delivery claims across restarts. Expired selections are pruned on use. A public scan may start once per 30 seconds and a notification once per 10 seconds across the app. A transactional claim blocks repeat attempts for the same normalized offer URL for 24 hours, including ambiguous provider failures or interrupted sends. Check Pushover before taking further action.

The fetcher restricts requests to public HTTPS on port 443. It checks resolved addresses, pins the connection to a validated IP with hostname verification, and checks each redirect (at most three). It reads at most 512,000 uncompressed bytes per feed, inspects 30 entries and retains at most six clear price candidates per feed. It strips HTML, deduplicates common tracking variants within each batch and skips ambiguous prices. GPT only selects source IDs and matching cents. Selected original links must pass a public HTTPS HEAD check. Some servers reject HEAD or return unsupported formats, so valid offers can be omitted. Partial failures are reported. Link checks do not independently verify inventory or checkout prices.

Run `make check-deals` for the focused offline tests or `make check` for all checks. Tests use temporary SQLite databases and mock feed, GPT and Pushover boundaries.

### Day 4 · Admin → Planner

Use the existing private Frontier settings (PRICER_FRONTIER_ENABLED=true, PRICER_FRONTIER_MODEL=openai/gpt-5.1 and PRICER_FRONTIER_KEY), PRICER_MODE=modal, a deployed Specialist and a published Frontier dataset index. Configure admin access with make admin-setup if needed. Restart with make dev. Optional alerts use PRICER_PUSHOVER_TOKEN and PRICER_PUSHOVER_USER.

Open Admin → Planner. The numbered diagram explains each handoff before any requests to providers. Pick one to four enabled sources by category and site. Clear the default selection to choose others. **Run preview** incurs GPT and Modal charges. Tick the checkbox before starting to authorize one alert instead. A preview records its winner, which will be excluded by canonical URL across restarts. Recent previews can still be sent manually from Notifications.

POST /api/admin/planner/start accepts {"source_ids":[1,2],"notify":false} and returns a run ID. GET /api/admin/planner/latest reads the last run, including timestamped agent events and final results, from the signed-in admin’s database records. Both require admin access and writes require X-Capstone-Admin. The UI polls while active. Reload to reconnect. Each new launch creates a separate record. An interrupted run is never resumed or resent. Check Notifications after a failure. The original synchronous POST /api/admin/planner/run still accepts {"batch":1,"notify":false} and shares the per-admin lease.

Each run checks its five-minute time budget between tool calls, uses a 30-second per-admin scan cooldown and estimates up to five unseen offers. The best dollar saving must reach both $5 and 10% of the estimated value. Estimates are uncertain. Pushover acceptance does not confirm device delivery.

GPT requests each operation through LiteLLM function calls. The planner exposes only valid tools for the current stage. `scan_the_internet_for_bargains` invokes the RSS scanner. GPT can request several distinct `estimate_true_value` calls together, executed sequentially through Ensemble. After all estimates, only `preview_deal` or the explicitly authorized `notify_user_of_deal` is available. The server checks the winner before recording it or contacting MessagingAgent. Each assistant tool request and its matching tool results stay in the conversation. A final tool-free acknowledgement adds up to one GPT request beyond the seven tool turns. The server reports the recorded result even if this last acknowledgement fails.
