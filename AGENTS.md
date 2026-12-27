# CapStone conventions

- Preserve user work. Leave changes unstaged for personal review. Do not commit, push, deploy or run paid providers without explicit authorization.
- Keep one top-level `src/`. Each backend member lives at `src/backend/<name>/<name>/` with its own `src/backend/<name>/pyproject.toml`. Use absolute imports, declare direct dependencies and connect local packages through uv workspace sources. Avoid path manipulation.
- Keep HTTP validation and configuration in pricing_api, provider adapters and orchestration in pricing_core, and GPU code in pricing_service. Import heavyweight model dependencies only inside remote methods.
- Keep pricing_api/main.py limited to app creation, startup validation and router registration. Put configuration in settings.py, provider wiring in dependencies.py, endpoints in routers/ and HTTP models in schemas/. Use FastAPI dependency overrides for offline tests.
- Use React, strict TypeScript and Tailwind in `src/frontend/app/`. Keep all secrets server-side. Update the ignored root .env locally and document settings in .env.example with safe defaults.
- Use Make from the repository root. Refresh uv.lock with uv lock after dependency changes and package-lock.json with npm install in src/frontend. Run make check before handoff. Mock network boundaries in tests and never silently substitute demo prices for provider errors.
- Keep Day 1 focused on single-product estimates. Document any changes to the API, setup or provider behavior.
- Before committing, run `make check-secrets` on the final staged snapshot and review staged paths. Never stage private environment files or admin passwords or hashes. Install the local guard with `make install-hooks` without replacing existing hooks.
