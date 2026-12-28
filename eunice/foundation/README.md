# 🏗️ Platform Foundation (`eunice/foundation/`)

Encapsulates all core application plumbing so feature modules (`execution/`) and cognitive logic (`core/`) stay cleanly isolated from startup, HTTP, configuration, and logging details.

## Submodules
- `api/` — FastAPI server, CORS, static UI mounting, and REST/SSE routes.
- `bootstrap/` — Preflight checks and `SystemLifecycle` startup/shutdown coordinator.
- `config/` — `settings.yaml` + `.env` Pydantic configuration and secret masking.
- `utils/` — Structured, secret-masking logger.
