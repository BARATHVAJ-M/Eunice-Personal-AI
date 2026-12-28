"""Focus #1 TDD tests: Driver transaction parity, versioned migrations, B-tree indexes, and vector column backfill."""
from __future__ import annotations

import inspect
import json
from unittest.mock import MagicMock

import pytest

from eunice.storage.contracts.base_driver import IDatabaseDriver
from eunice.storage.drivers.postgres_driver import PostgresDriver
from eunice.storage.drivers.sqlite_driver import SQLiteDriver
from eunice.storage.engines.vector.vector_store import SQLiteVectorRepository
from eunice.storage.migrations.migrator import DatabaseMigrator


def test_driver_transaction_signature_parity():
    for cls in (IDatabaseDriver, SQLiteDriver, PostgresDriver):
        sig = inspect.signature(cls.transaction)
        assert "immediate" in sig.parameters, f"{cls.__name__}.transaction missing 'immediate' parameter"
        assert sig.parameters["immediate"].default is False

    pg = PostgresDriver("postgresql://user:pass@localhost:5432/eunice")
    fake_conn = MagicMock()
    pg.connect = MagicMock(return_value=fake_conn)
    with pg.transaction(immediate=True):
        pass
    fake_conn.commit.assert_called_once()


def test_sqlite_pragmas_and_schema_migrations_idempotent(tmp_path):
    db_file = tmp_path / "focus1.db"
    driver = SQLiteDriver(str(db_file))
    try:
        DatabaseMigrator.run_migrations(driver)
        DatabaseMigrator.run_migrations(driver)  # must remain idempotent

        assert driver.fetch_one("PRAGMA foreign_keys")["foreign_keys"] == 1
        assert driver.fetch_one("PRAGMA temp_store")["temp_store"] == 2  # MEMORY
        assert driver.fetch_one("PRAGMA cache_size")["cache_size"] == -16000

        versions = driver.fetch_all("SELECT version, name FROM schema_migrations ORDER BY version ASC")
        assert len(versions) >= 1
        assert [v["version"] for v in versions] == sorted({v["version"] for v in versions})
    finally:
        driver.disconnect()


def test_legacy_vector_documents_metadata_backfill(tmp_path):
    db_file = tmp_path / "legacy_vec.db"
    driver = SQLiteDriver(str(db_file))
    try:
        # Simulate pre-Focus-1 legacy 4-column vector_documents table
        driver.execute_script(
            """
            CREATE TABLE conversations (
                conversation_id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                model_name TEXT NOT NULL,
                created_at REAL NOT NULL,
                updated_at REAL NOT NULL
            );
            CREATE TABLE vector_documents (
                doc_id TEXT PRIMARY KEY,
                text TEXT NOT NULL,
                embedding_json TEXT NOT NULL,
                metadata_json TEXT DEFAULT '{}'
            );
            """
        )
        meta_fact = json.dumps({"category": "fact", "updated_at": 1700000123.5})
        meta_study = json.dumps({
            "category": "study_chunk",
            "vault_id": "vault-abc",
            "file_id": "file-123",
            "updated_at": 1700000456.0,
        })
        driver.execute(
            "INSERT INTO vector_documents (doc_id, text, embedding_json, metadata_json) VALUES (?, ?, ?, ?)",
            ("fact-1", "User prefers concise code", "[0.1, 0.2]", meta_fact),
        )
        driver.execute(
            "INSERT INTO vector_documents (doc_id, text, embedding_json, metadata_json) VALUES (?, ?, ?, ?)",
            ("study_chunk:vault-abc:file-123:0", "Deadlock note", "[0.3, 0.4]", meta_study),
        )

        DatabaseMigrator.run_migrations(driver)

        row_fact = driver.fetch_one(
            "SELECT category, vault_id, file_id, updated_at FROM vector_documents WHERE doc_id = ?",
            ("fact-1",),
        )
        assert row_fact == {
            "category": "fact",
            "vault_id": None,
            "file_id": None,
            "updated_at": 1700000123.5,
        }

        row_study = driver.fetch_one(
            "SELECT category, vault_id, file_id, updated_at FROM vector_documents WHERE doc_id = ?",
            ("study_chunk:vault-abc:file-123:0",),
        )
        assert row_study == {
            "category": "study_chunk",
            "vault_id": "vault-abc",
            "file_id": "file-123",
            "updated_at": 1700000456.0,
        }
    finally:
        driver.disconnect()


def test_hot_queries_use_indexes_no_temp_btree(tmp_path):
    db_file = tmp_path / "plans.db"
    driver = SQLiteDriver(str(db_file))
    try:
        DatabaseMigrator.run_migrations(driver)

        checks = [
            (
                "list_conversations",
                "EXPLAIN QUERY PLAN SELECT conversation_id, title, model_name, is_pinned, expires_at, created_at, updated_at "
                "FROM conversations ORDER BY is_pinned DESC, updated_at DESC LIMIT ?",
                (30,),
            ),
            (
                "cleanup_expired",
                "EXPLAIN QUERY PLAN SELECT conversation_id FROM conversations "
                "WHERE is_pinned = 0 AND expires_at IS NOT NULL AND expires_at < ?",
                (1000.0,),
            ),
            (
                "list_tasks",
                "EXPLAIN QUERY PLAN SELECT * FROM tasks ORDER BY updated_at DESC LIMIT ?",
                (25,),
            ),
            (
                "tasks_by_conv",
                "EXPLAIN QUERY PLAN SELECT * FROM tasks WHERE conversation_id = ?",
                ("conv-1",),
            ),
            (
                "audit_by_task",
                "EXPLAIN QUERY PLAN SELECT * FROM audit_logs WHERE task_id = ? ORDER BY timestamp ASC",
                ("task-1",),
            ),
            (
                "vector_by_category",
                "EXPLAIN QUERY PLAN SELECT doc_id, text, metadata_json FROM vector_documents "
                "WHERE category = ? ORDER BY updated_at DESC LIMIT ?",
                ("fact", 50),
            ),
        ]

        for label, sql, params in checks:
            plan_rows = driver.fetch_all(sql, params)
            details = " | ".join(str(r.get("detail") or "") for r in plan_rows)
            assert "USE TEMP B-TREE FOR ORDER BY" not in details, f"{label} still sorting in temp B-tree: {details}"
            assert "USING" in details and "INDEX" in details, f"{label} did not use an index: {details}"
    finally:
        driver.disconnect()


@pytest.mark.asyncio
async def test_vector_repo_populates_and_queries_indexed_columns(tmp_path):
    db_file = tmp_path / "vec_ops.db"
    driver = SQLiteDriver(str(db_file))
    try:
        DatabaseMigrator.run_migrations(driver)
        repo = SQLiteVectorRepository(driver)

        await repo.upsert_vector(
            doc_id="fact-1",
            text="Prefer pytest over unittest",
            embedding=[1.0, 0.0],
            metadata={"category": "fact", "updated_at": 100.0},
        )
        await repo.upsert_vector(
            doc_id="study_chunk:v1:f1:0",
            text="Mutex prevents race conditions",
            embedding=[0.0, 1.0],
            metadata={"category": "study_chunk", "vault_id": "v1", "file_id": "f1", "updated_at": 200.0},
        )

        row = driver.fetch_one(
            "SELECT category, vault_id, file_id, updated_at FROM vector_documents WHERE doc_id = ?",
            ("study_chunk:v1:f1:0",),
        )
        assert row == {
            "category": "study_chunk",
            "vault_id": "v1",
            "file_id": "f1",
            "updated_at": 200.0,
        }

        assert await repo.count_vectors(category="fact") == 1
        assert await repo.count_vectors(exclude_categories=("study_chunk", "study_summary")) == 1
        facts = await repo.list_vectors(category="fact", limit=10)
        assert [f["doc_id"] for f in facts] == ["fact-1"]
    finally:
        driver.disconnect()
