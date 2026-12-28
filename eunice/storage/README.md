# 💾 Storage Module (Layer 7: Persistence & Audit Layer)
**Role:** Local SQLite database handling conversations, messages, task history, and audit logs.

### Encapsulation Rules:
- Manages the SQLite database (`data/eunice.db`).
- Handles SQL tables: `conversations`, `messages`, `tasks`, `task_steps`.
- Changes to database schema or swapping SQLite for DuckDB/PostgreSQL stay completely isolated here.
