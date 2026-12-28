# 📋 Task Manager Module (`eunice/core/tasks/`)

Encapsulates the full task lifecycle (`Plan -> Persist -> Shield Gate -> Execute -> Verify -> Summarize`):
- `schemas.py` — `TaskRunMode` (`auto`, `chat`, `task`) and UI-ready `TaskStreamEvent` SSE schema.
- `runner.py` — `TaskRunner` handling LLM JSON planning, SQLite persistence, and `CognitiveOrchestrator` execution.
- `service.py` — `TaskManagerService` facade exposing `execute_goal()`, `resolve_approval()`, `cancel_task()`, and `list_recent_tasks()`.
