"""Focus #4 TDD tests: Bounded SQLite connection pool, covered trim gate, and clean core->execution layering."""
from __future__ import annotations

import ast
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

import pytest

from eunice.core.schemas.contracts import Message
from eunice.storage.drivers.sqlite_driver import SQLiteDriver
from eunice.storage.engines.sqlite.conversation_repo import SQLiteConversationRepository
from eunice.storage.migrations.migrator import DatabaseMigrator

EUNICE_DIR = Path(__file__).resolve().parents[1]


def test_sqlite_driver_bounds_connection_pool_under_concurrency(tmp_path):
    db_file = tmp_path / "pooled.db"
    driver = SQLiteDriver(str(db_file), max_pool_size=4)
    try:
        DatabaseMigrator.run_migrations(driver)

        def worker(idx: int) -> int:
            with driver.transaction(immediate=True):
                driver.execute(
                    "INSERT INTO conversations (conversation_id, title, model_name, is_pinned, expires_at, created_at, updated_at) "
                    "VALUES (?, ?, ?, 0, NULL, ?, ?)",
                    (f"c-{idx}", f"Title {idx}", "qwen3.5:4b", float(idx), float(idx)),
                )
            rows = driver.fetch_all("SELECT conversation_id FROM conversations WHERE conversation_id = ?", (f"c-{idx}",))
            return len(rows)

        with ThreadPoolExecutor(max_workers=16) as pool:
            results = list(pool.map(worker, range(24)))

        assert results == [1] * 24
        assert len(driver._open_connections) <= 4
    finally:
        driver.disconnect()


@pytest.mark.asyncio
async def test_trim_excess_messages_skips_delete_when_under_cap(tmp_path):
    db_file = tmp_path / "trim_gate.db"
    driver = SQLiteDriver(str(db_file))
    try:
        DatabaseMigrator.run_migrations(driver)
        repo = SQLiteConversationRepository(driver)

        for idx in range(3):
            await repo.save_message(
                Message(
                    message_id=f"m-{idx}",
                    conversation_id="conv-trim",
                    role="user",
                    content=f"msg {idx}",
                    timestamp=100.0 + idx,
                )
            )

        with patch.object(driver, "execute", wraps=driver.execute) as spy_exec:
            deleted = await repo.trim_excess_messages("conv-trim", max_messages=5)
            assert deleted == 0
            delete_calls = [
                call for call in spy_exec.call_args_list if "DELETE" in str(call.args[0]).upper()
            ]
            assert len(delete_calls) == 0

        trimmed = await repo.trim_excess_messages("conv-trim", max_messages=2)
        assert trimmed == 1
        remaining = await repo.get_messages("conv-trim", limit=10)
        assert [m.message_id for m in remaining] == ["m-1", "m-2"]
    finally:
        driver.disconnect()


def test_core_documents_has_no_execution_imports():
    docs_dir = EUNICE_DIR / "core" / "documents"
    for py_file in docs_dir.rglob("*.py"):
        if "__pycache__" in py_file.parts:
            continue
        tree = ast.parse(py_file.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            mods = []
            if isinstance(node, ast.Import):
                mods = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module:
                mods = [node.module]
            for mod in mods:
                assert not mod.startswith("eunice.execution"), (
                    f"Direct execution import '{mod}' still present in {py_file}"
                )
