# AgentPrice · Product pricing and deal discovery

AgentPrice estimates what a product is worth and compares that estimate with advertised deals. Enter a description to compare pricing models, or run the Planner to scan RSS feeds, evaluate offers and follow each agent’s work in a live timeline.

**[Quick start](#quick-start) · [Architecture](#architecture) · [Make commands](#make-commands) · [Setup and troubleshooting](docs/guide.md)**

## How a deal is evaluated

Suppose a microphone is advertised for **$70**. The Specialist estimates **$100** and the Frontier estimates **$90** using similar products. The Ensemble combines them into **$98**, giving an estimated saving of **$28**. These numbers illustrate the calculation. Actual estimates depend on the listing and models.

| Agent | Responsibility |
| --- | --- |
| Planner | Uses GPT function calls to coordinate a scan, request valuations and select one eligible offer. |
| Scanner | Reads configured RSS or Atom feeds and extracts up to five candidates with prices and source links. |
| Frontier | Embeds the description with MiniLM, retrieves five comparable products from Chroma and gives their descriptions and prices to GPT. This is retrieval-augmented generation (RAG). |
| Specialist | Runs a fine-tuned Llama 3.2 3B model on Modal to estimate the product’s USD price. |
| Ensemble | Combines 80% of the Specialist estimate with 20% of the Frontier estimate. |
| Messaging | Summarizes the selected deal and sends a Pushover alert when an admin authorizes it. |

The backend checks that the winner saves at least **$5 and 10%** of its estimated value. A preview records the winner without sending a notification. The Planner skips previously surfaced URLs on future runs.

## Quick start

Use Python 3.11+, uv, Make and Node.js 24 with npm. Run these commands from the repository root after cloning. If you use nvm, select Node 24 with `nvm use 24` first.

```sh
make setup
make dev
```

1. Open [AgentPrice](http://localhost:5173) and choose the microphone example or type a product description.
2. Select **Specialist**. With a fresh configuration, every valid input returns **$129**. This fixed response lets you verify the React → FastAPI flow without credentials, model downloads or paid inference.
3. Open [FastAPI’s interactive API docs](http://127.0.0.1:8000/docs) to inspect the endpoints. Stop both servers with Ctrl+C.

`make setup` preserves an existing `.env`. Check your active settings before submitting data. Live estimates, deal scans and Planner previews can incur charges. Keep keys in the ignored root `.env` and restart the API after changes.

### Choose what to explore

| Goal | Requirements |
| --- | --- |
| [Visualize product clusters](docs/guide.md#visualize-existing-embeddings) | Admin login and a [local Chroma index](docs/guide.md#local-training-index-commands). Compare 2D and 3D t-SNE projections without paid inference. |
| [Compare prices](docs/guide.md#single-product-pricing-methods) | Frontier uses the local index and a model key. Ensemble also needs a live Specialist. |
| [Scan deals](docs/guide.md#manual-deal-scanning) | Configured GPT access and public feeds. Manual scanning works independently of the pricing models. |
| [Run the Planner](docs/guide.md#planner) | Admin login, enabled feeds and both live pricing methods. Pushover is optional. |

## Architecture

```mermaid
flowchart TD
    UI["React · TypeScript · Tailwind"] -->|RTK Query| API["FastAPI"]
    API -->|Product estimate| Pricing["Pricing core"]
    API -->|Admin run| Planner["Planner · GPT tool calls"]
    API -->|Manual scan| Scanner["Scanner"]
    Planner --> Scanner
    Scanner --> Feeds["RSS / Atom"]
    Planner --> Ensemble["Ensemble"]
    Pricing --> Ensemble
    Pricing --> Specialist["Specialist · Modal"]
    Pricing --> Frontier["Frontier · GPT"]
    Ensemble --> Specialist
    Ensemble --> Frontier
    Frontier -->|Nearest products| Chroma["Chroma"]
    API -->|Admin data jobs| Index["MiniLM indexing"]
    Index --> Chroma
    Planner -->|Authorized alert| Messaging["Messaging · Pushover"]
    API -->|Accounts, jobs and run history| DB["SQLAlchemy · SQLite"]
```

**SQLite** holds application records, including admin accounts, feeds, notification attempts and progress. **Chroma** stores product embeddings and metadata for similarity search. The UI polls FastAPI for progress while background workers run.

### Multiple admin accounts

```sh
make admin-setup
make admin-add
```

Run the first command once for the original login. Repeat the second for each additional admin. Both prompt privately and store salted Argon2id password hashes. Restart the API after initial setup and open [Admin](http://localhost:5173/#admin).

Admins can run the Planner concurrently and see their own timelines. Feeds, surfaced offers, the notification inbox and product indexes are shared. Only one download or rebuild can write to the library at a time. [Account details](docs/guide.md#multiple-admins)

### Code map

Each Python package has its own `pyproject.toml` in the [uv workspace](pyproject.toml).

| Layer | Where to start |
| --- | --- |
| React and RTK Query | [App](src/frontend/app/App.tsx) · [Planner view](src/frontend/app/admin/Planner.tsx) · [API client](src/frontend/app/api.ts) |
| FastAPI | [App factory](src/backend/pricing_api/pricing_api/main.py) · [Routes](src/backend/pricing_api/pricing_api/routers) · [Dependencies](src/backend/pricing_api/pricing_api/dependencies.py) |
| Agent orchestration | [Planning agent](src/backend/agents/agents/planning_agent.py) · [Background run](src/backend/pricing_api/pricing_api/services/planner.py) · [Pricing core](src/backend/pricing_core/pricing_core) |
| Models and integrations | [LLM client](src/backend/llm/llm/client.py) · [Modal service](src/backend/pricing_service) · [Notifications](src/backend/notifications) |
| Data | [SQL tables](src/backend/deals/deals/database.py) · [Workflow reservations](src/backend/deals/deals/workflows.py) · [Retrieval](src/backend/retrieval/retrieval) |
| Tests | [Backend](tests) · [Multi-admin isolation](tests/test_multi_admin.py) · [Frontend](src/frontend/tests) |

## Make commands

Run from the repository root. The [Makefile](Makefile) uses the Python and npm lockfiles for repeatable installs.

| Command | Purpose |
| --- | --- |
| `make setup` | Install both workspaces and copy [.env.example](.env.example) if needed. |
| `make sync` / `make install-ui` | Refresh Python or frontend dependencies separately. |
| `make dev` | Start Uvicorn and Vite together with reload. |
| `make api` / `make ui` | Run one server in its own terminal. |
| `make admin-setup` / `make admin-add` | Set or replace the original login, or create another account. |
| `make retrieval-setup` | Install the optional local embedding dependencies. |
| `make data-download` / `make data-validate` | Fetch the Lite training split by default, then validate it locally. |
| `make index-products` / `make index-status` | Build the Chroma index or inspect its status. See [dataset options](docs/guide.md#local-training-index-commands). |
| `make test` / `make check-deals` | Run backend and frontend tests, or the focused deal tests. |
| `make lint` / `make build` | Check Python style or type-check and build the React app. |
| `make install-hooks` / `make check-secrets` | Install the local commit guard or check staged files. [Guard limitations](docs/guide.md#local-commit-protection) |
| `make check` | Run the staged secret check, lint, tests and frontend build. Provider calls are mocked in tests. |
| `make deploy` | Publish the optional Modal GPU service. Requires credentials and may incur costs. [Prerequisites](docs/guide.md#optional-providers) |

## Project background

The capstone project in [Ed Donner’s](https://www.udemy.com/user/ed-donner-3/) LLM Engineering course on Udemy inspired me to build my own version of the deal finder. I completed the course and wanted to make it easier to see how the agents work together. I built a modular FastAPI backend and a React interface with a live timeline of agent activity, configurable RSS feeds and separate admin accounts.

The [data loader](src/backend/retrieval/retrieval/source.py) pins the training datasets and embedding model used for local retrieval.
