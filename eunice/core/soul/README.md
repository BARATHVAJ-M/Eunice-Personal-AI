# 🧠 THE SOUL (`eunice/core/soul/`)

Self-contained, file-based identity, TARS personality dials, and user profile module.

## Files
- `identity.md` — Fixed core rules, voice, and honesty boundaries.
- `personality.yaml` — Adjustable TARS dials (`humor`, `honesty`, `bluntness`, `proactivity`, 0–100).
- `user_profile.yaml` — Human profile (name, routine, ongoing projects, preferred answer style).
- `schemas.py` — Pydantic contracts (`PersonalityDials`, `UserProfile`, `SoulSnapshot`).
- `store.py` — `ISoulStore` interface + `YamlSoulStore` file reader/writer (hot-reloads edits).
- `compiler.py` — `SoulCompiler` assembling compact chat or tool-aware planner prompts.
- `service.py` — `SoulService` facade + default `soul_service` DI instance.
