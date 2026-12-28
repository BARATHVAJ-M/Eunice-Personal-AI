"""Focus #2 TDD tests: float32 BLOB vector storage, NumPy scoring, batched upserts, and SQL vault/file scoping."""
from __future__ import annotations

import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import numpy as np
import pytest

from eunice.core.documents.service import StudyVaultService
from eunice.storage.drivers.sqlite_driver import SQLiteDriver
from eunice.storage.engines.sqlite.vault_repo import SQLiteVaultRepository
from eunice.storage.engines.vector.vector_store import SQLiteVectorRepository
from eunice.storage.migrations.migrator import DatabaseMigrator


def test_migrator_v3_adds_and_backfills_embedding_blob(tmp_path):
    db_file = tmp_path / "focus2_legacy.db"
    driver = SQLiteDriver(str(db_file))
    try:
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
                metadata_json TEXT DEFAULT '{}',
                category TEXT,
                vault_id TEXT,
                file_id TEXT,
                updated_at REAL NOT NULL DEFAULT 0
            );
            CREATE TABLE schema_migrations (
                version INTEGER PRIMARY KEY,
                name TEXT NOT NULL,
                applied_at REAL NOT NULL
            );
            INSERT INTO schema_migrations (version, name, applied_at) VALUES (1, 'v1', 1.0), (2, 'v2', 2.0);
            INSERT INTO vector_documents (doc_id, text, embedding_json, metadata_json, category, updated_at)
            VALUES ('fact-legacy', 'Old JSON vector row', '[0.25, 0.5, 0.75, 1.0]', '{"category": "fact"}', 'fact', 100.0);
            """
        )

        DatabaseMigrator.run_migrations(driver)

        versions = [r["version"] for r in driver.fetch_all("SELECT version FROM schema_migrations ORDER BY version ASC")]
        assert 3 in versions

        row = driver.fetch_one(
            "SELECT embedding_blob FROM vector_documents WHERE doc_id = ?",
            ("fact-legacy",),
        )
        assert row is not None and row["embedding_blob"] is not None
        decoded = np.frombuffer(bytes(row["embedding_blob"]), dtype=np.float32)
        assert np.allclose(decoded, np.array([0.25, 0.5, 0.75, 1.0], dtype=np.float32))
    finally:
        driver.disconnect()


@pytest.mark.asyncio
async def test_upsert_vectors_batch_atomic_and_fts_searchable(tmp_path):
    db_file = tmp_path / "focus2_batch.db"
    driver = SQLiteDriver(str(db_file))
    try:
        DatabaseMigrator.run_migrations(driver)
        repo = SQLiteVectorRepository(driver)

        items = [
            {
                "doc_id": f"study_chunk:v1:f1:{i}",
                "text": f"Deadlock avoidance Banker algorithm section {i}",
                "embedding": [1.0 if i == 7 else 0.0, 0.1, 0.0],
                "metadata": {
                    "category": "study_chunk",
                    "vault_id": "v1",
                    "file_id": "f1",
                    "chunk_index": i,
                    "updated_at": 1000.0 + i,
                },
            }
            for i in range(25)
        ]

        await repo.upsert_vectors_batch(items)

        count = await repo.count_vectors(category="study_chunk")
        assert count == 25

        row7 = driver.fetch_one(
            "SELECT embedding_blob FROM vector_documents WHERE doc_id = ?",
            ("study_chunk:v1:f1:7",),
        )
        assert row7 is not None and row7["embedding_blob"] is not None
        vec7 = np.frombuffer(bytes(row7["embedding_blob"]), dtype=np.float32)
        assert len(vec7) == 3

        by_file = await repo.get_vectors_by_file("v1", "f1")
        assert len(by_file) == 25
        assert by_file[0]["metadata"]["chunk_index"] == 0
        assert by_file[-1]["metadata"]["chunk_index"] == 24
    finally:
        driver.disconnect()


@pytest.mark.asyncio
async def test_search_similar_uses_blob_and_strict_vault_file_scope(tmp_path):
    db_file = tmp_path / "focus2_scope.db"
    driver = SQLiteDriver(str(db_file))
    try:
        DatabaseMigrator.run_migrations(driver)
        repo = SQLiteVectorRepository(driver)

        await repo.upsert_vectors_batch(
            [
                {
                    "doc_id": "study_chunk:vaultA:file1:0",
                    "text": "Virtual memory paging basics",
                    "embedding": [1.0, 0.0, 0.0],
                    "metadata": {"category": "study_chunk", "vault_id": "vaultA", "file_id": "file1", "updated_at": 10.0},
                },
                {
                    "doc_id": "study_chunk:vaultA:file2:0",
                    "text": "Semaphore synchronization mutex",
                    "embedding": [0.95, 0.05, 0.0],
                    "metadata": {"category": "study_chunk", "vault_id": "vaultA", "file_id": "file2", "updated_at": 20.0},
                },
                {
                    "doc_id": "study_chunk:vaultB:file9:0",
                    "text": "Virtual memory paging other vault",
                    "embedding": [1.0, 0.0, 0.0],
                    "metadata": {"category": "study_chunk", "vault_id": "vaultB", "file_id": "file9", "updated_at": 30.0},
                },
            ]
        )
        # Blank out embedding_json on vaultA rows to prove search computes cosine from embedding_blob!
        driver.execute("UPDATE vector_documents SET embedding_json = '[]' WHERE vault_id = 'vaultA'")

        hits_vault_a = await repo.search_similar(
            query_embedding=[1.0, 0.0, 0.0],
            limit=5,
            query_text="Virtual memory",
            category="study_chunk",
            vault_id="vaultA",
        )
        assert hits_vault_a
        assert all(h["metadata"]["vault_id"] == "vaultA" for h in hits_vault_a)
        assert hits_vault_a[0]["doc_id"] == "study_chunk:vaultA:file1:0"
        assert hits_vault_a[0]["similarity_score"] > 0.99

        hits_file2 = await repo.search_similar(
            query_embedding=[1.0, 0.0, 0.0],
            limit=5,
            query_text="Virtual memory",
            category="study_chunk",
            vault_id="vaultA",
            file_ids={"file2"},
        )
        assert [h["doc_id"] for h in hits_file2] == ["study_chunk:vaultA:file2:0"]
    finally:
        driver.disconnect()


@pytest.mark.asyncio
async def test_study_vault_sync_uses_batch_upsert_and_single_query_chunk_fetch(tmp_path):
    notes_dir = tmp_path / "study_notes"
    notes_dir.mkdir()
    sample_md = notes_dir / "algorithms.md"
    # Long text spanning multiple chunks
    sample_md.write_text("\n\n".join(f"Section {i}: Dijkstra shortest path theorem details. " * 25 for i in range(6)), encoding="utf-8")

    db_file = tmp_path / "focus2_svc.db"
    driver = SQLiteDriver(str(db_file))
    try:
        DatabaseMigrator.run_migrations(driver)
        vault_repo = SQLiteVaultRepository(driver)
        real_vec = SQLiteVectorRepository(driver)

        calls = {"upsert_one": 0, "upsert_batch": 0, "get_one": 0, "get_by_file": 0}

        class SpyVectorRepo:
            async def upsert_vector(self, *a, **kw):
                calls["upsert_one"] += 1
                return await real_vec.upsert_vector(*a, **kw)

            async def upsert_vectors_batch(self, items):
                calls["upsert_batch"] += 1
                return await real_vec.upsert_vectors_batch(items)

            async def get_vector(self, doc_id):
                calls["get_one"] += 1
                return await real_vec.get_vector(doc_id)

            async def get_vectors_by_file(self, vault_id, file_id, limit=None):
                calls["get_by_file"] += 1
                return await real_vec.get_vectors_by_file(vault_id, file_id, limit=limit)

            async def delete_vectors_by_prefix(self, prefix):
                return await real_vec.delete_vectors_by_prefix(prefix)

            async def delete_vector(self, doc_id):
                return await real_vec.delete_vector(doc_id)

            async def list_vectors(self, category=None, limit=50):
                return await real_vec.list_vectors(category=category, limit=limit)

            async def search_similar(self, *a, **kw):
                return await real_vec.search_similar(*a, **kw)

            async def count_vectors(self, *a, **kw):
                return await real_vec.count_vectors(*a, **kw)

        embedder = SimpleNamespace(
            get_embedding=AsyncMock(return_value=[0.1, 0.2, 0.3]),
            get_embeddings_batch=AsyncMock(side_effect=lambda texts, batch_size=16: [[0.1, 0.2, 0.3] for _ in texts]),
        )
        svc = StudyVaultService(
            vault_repo=vault_repo,
            vector_repo=SpyVectorRepo(),
            embedder=embedder,
        )
        vault = await svc.register_vault(str(notes_dir), name="Algo Notes")
        res = await svc.sync_vault(vault["vault_id"], generate_summaries=False)
        assert res["chunks_written"] >= 2
        assert calls["upsert_batch"] == 1
        assert calls["upsert_one"] == 0

        file_row = (await svc.list_vault_files(vault["vault_id"]))[0]
        chunks = await svc._fetch_file_chunks(
            vault_id=vault["vault_id"],
            file_id=file_row["file_id"],
            chunk_count=file_row["chunk_count"],
        )
        assert len(chunks) == file_row["chunk_count"]
        assert calls["get_by_file"] == 1
        assert calls["get_one"] == 0
    finally:
        driver.disconnect()
