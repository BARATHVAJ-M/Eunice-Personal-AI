"""Phase 2 Storage, Hybrid FTS5+Vector Search, and Media Blob Store Tests."""
from __future__ import annotations

import base64
from pathlib import Path

from fastapi.testclient import TestClient
import pytest

from eunice.foundation.api.server import app
from eunice.storage import db_factory
from eunice.storage.drivers.sqlite_driver import SQLiteDriver
from eunice.storage.engines.media_store import LocalMediaStore
from eunice.storage.engines.sqlite.repositories import (
    SQLiteAuditRepository,
    SQLiteConversationRepository,
    SQLiteScheduleRepository,
    SQLiteTaskRepository,
    SQLiteVaultRepository,
)
from eunice.storage.factory import DatabaseFactory

_PNG_1X1_B64 = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="


def test_sqlite_pragmas_and_immediate_transactions(tmp_path):
    db_file = tmp_path / "pragmas.db"
    driver = SQLiteDriver(str(db_file))
    try:
        fk = driver.fetch_one("PRAGMA foreign_keys")
        busy = driver.fetch_one("PRAGMA busy_timeout")
        mode = driver.fetch_one("PRAGMA journal_mode")
        assert fk["foreign_keys"] == 1
        assert busy["timeout"] >= 5000
        assert str(mode["journal_mode"]).lower() == "wal"

        driver.execute("CREATE TABLE items (id INTEGER PRIMARY KEY, name TEXT)")
        with driver.transaction(immediate=True):
            driver.execute("INSERT INTO items (name) VALUES (?)", ("alpha",))
        assert driver.fetch_one("SELECT name FROM items WHERE id = 1")["name"] == "alpha"
    finally:
        driver.disconnect()


@pytest.mark.asyncio
async def test_fts5_triggers_backfill_and_hybrid_search(tmp_path):
    db = DatabaseFactory(f"sqlite:///{(tmp_path / 'fts.db').as_posix()}", auto_init=True)
    vec_repo = db.get_vector_repository()
    driver = db.get_driver()

    # Verify FTS5 virtual table exists
    fts_row = driver.fetch_one(
        "SELECT 1 AS ok FROM sqlite_master WHERE type='table' AND name='vector_documents_fts'"
    )
    assert fts_row and fts_row["ok"] == 1

    await vec_repo.upsert_vector(
        doc_id="fact-1",
        text="Banker algorithm prevents system deadlock cleanly",
        embedding=[1.0, 0.0],
        metadata={"category": "fact"},
    )
    await vec_repo.upsert_vector(
        doc_id="fact-2",
        text="Virtual memory uses page tables and TLB caching",
        embedding=[0.0, 1.0],
        metadata={"category": "fact"},
    )

    # Search via FTS5 BM25 + empty/weak vector
    hits = await vec_repo.search_similar(query_embedding=[], limit=2, query_text="deadlock banker")
    assert hits[0]["doc_id"] == "fact-1"
    assert hits[0]["similarity_score"] > 0.0

    # Update & delete stay cleanly synced via FTS5 triggers (no SQLITE_CORRUPT_VTAB)
    await vec_repo.upsert_vector(
        doc_id="fact-1",
        text="Round robin CPU scheduler uses time quantum",
        embedding=[1.0, 0.0],
        metadata={"category": "fact"},
    )
    updated_hits = await vec_repo.search_similar(query_embedding=[], limit=2, query_text="quantum scheduler")
    assert updated_hits[0]["doc_id"] == "fact-1"
    assert await vec_repo.delete_vector("fact-1") is True
    db.disconnect_all()


def test_media_blob_store_save_serve_traversal_and_cleanup(tmp_path, monkeypatch):
    store = LocalMediaStore(tmp_path / "media")
    urls = store.save_base64_images("conv-abc", [_PNG_1X1_B64])
    assert len(urls) == 1
    assert urls[0].startswith("/api/media/conv-abc/")
    fname = urls[0].rsplit("/", 1)[-1]
    assert fname.endswith(".png")

    resolved = store.resolve_media_path("conv-abc", fname)
    assert resolved.read_bytes() == base64.b64decode(_PNG_1X1_B64)

    with pytest.raises(ValueError):
        store.resolve_media_path("..", "secret.txt")
    with pytest.raises(ValueError):
        store.resolve_media_path("conv-abc", "../secret.txt")

    saved_media_store = db_factory.media_store
    monkeypatch.setattr(db_factory, "media_store", store)
    try:
        with TestClient(app) as client:
            ok_res = client.get(urls[0])
            assert ok_res.status_code == 200
            assert ok_res.content == base64.b64decode(_PNG_1X1_B64)
            bad_res = client.get("/api/media/conv-abc/missing.png")
            assert bad_res.status_code == 404
    finally:
        monkeypatch.setattr(db_factory, "media_store", saved_media_store)

    assert store.delete_conversation_media("conv-abc") is True
    assert not (tmp_path / "media" / "conv-abc").exists()


def test_repository_reexport_shim_compat():
    assert SQLiteConversationRepository is not None
    assert SQLiteTaskRepository is not None
    assert SQLiteScheduleRepository is not None
    assert SQLiteAuditRepository is not None
    assert SQLiteVaultRepository is not None
