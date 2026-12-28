# 🧠 Unified Memory System (`eunice/core/memory/`)

Built with strict **Onion Architecture** (`Outer > Middle < Inner`) and **Zero Hardcoding**:

- `domain/` (**Inner Layer**): Pure contracts (`IShortTermStore`, `ILongTermStore`, `IEmbeddingProvider`), Pydantic models (`MemoryCategory`, `MemoryRecord`, `MemoryPolicyConfig`), and secret guard (`validate_safe_memory_text`). Zero DB, HTTP, or settings imports.
- `services/` (**Middle Layer**): `ShortTermMemoryManager` (30-day rolling TTL + message caps), `LongTermMemoryManager` (100% user-explicit Facts, Skills, Saved Chats), and `UnifiedMemoryService` facade.
- Concrete SQLite/Ollama adapters and YAML configuration are injected from the **Outer Layer** at boot (`foundation/bootstrap/lifecycle.py`).
