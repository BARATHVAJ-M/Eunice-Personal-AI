"""SQLite & PostgreSQL Vector Repository with Float32 BLOB Storage, NumPy Cosine & FTS5 Hybrid Search."""
from __future__ import annotations

import asyncio
import json
import re
from typing import Any, Collection, Dict, List, Optional, Tuple

import numpy as np

from eunice.foundation.utils.logger import logger
from eunice.storage.contracts.base_driver import IDatabaseDriver
from eunice.storage.contracts.vector_repo import IVectorRepository

_TOKEN_RE = re.compile(r"[a-z0-9]{2,}")

_UPSERT_VECTOR_SQL = """
INSERT INTO vector_documents
(doc_id, text, embedding_json, embedding_blob, metadata_json, category, vault_id, file_id, updated_at)
VALUES (?, ?, '[]', ?, ?, ?, ?, ?, ?)
ON CONFLICT (doc_id) DO UPDATE SET
    text = EXCLUDED.text,
    embedding_json = EXCLUDED.embedding_json,
    embedding_blob = EXCLUDED.embedding_blob,
    metadata_json = EXCLUDED.metadata_json,
    category = EXCLUDED.category,
    vault_id = EXCLUDED.vault_id,
    file_id = EXCLUDED.file_id,
    updated_at = EXCLUDED.updated_at
"""


def _safe_json_loads(raw: Optional[str], default: Any) -> Any:
    if not raw:
        return default
    try:
        return json.loads(raw)
    except (json.JSONDecodeError, TypeError) as exc:
        logger.warning(f"Corrupt JSON in vector_documents: {exc}")
        return default


def _encode_float32_blob(embedding: List[float]) -> Optional[bytes]:
    if not embedding:
        return None
    return np.asarray(embedding, dtype=np.float32).tobytes()


def _decode_row_vector(row: Dict[str, Any]) -> Optional[np.ndarray]:
    blob = row.get("embedding_blob")
    if blob:
        raw_bytes = bytes(blob)
        if len(raw_bytes) >= 4 and len(raw_bytes) % 4 == 0:
            return np.frombuffer(raw_bytes, dtype=np.float32)
    raw_json = row.get("embedding_json")
    if raw_json and raw_json != "[]":
        parsed = _safe_json_loads(raw_json, [])
        if isinstance(parsed, list) and parsed:
            return np.asarray(parsed, dtype=np.float32)
    return None


class SQLiteVectorRepository(IVectorRepository):
    """Local vector storage via IDatabaseDriver with float32 BLOB NumPy scoring and FTS5 pre-filtering."""

    def __init__(self, driver: IDatabaseDriver):
        self.driver = driver

    @staticmethod
    def _cosine_similarity(vec1: List[float], vec2: List[float]) -> float:
        if not vec1 or not vec2 or len(vec1) != len(vec2):
            return 0.0
        a = np.asarray(vec1, dtype=np.float32)
        b = np.asarray(vec2, dtype=np.float32)
        n1 = float(np.linalg.norm(a))
        n2 = float(np.linalg.norm(b))
        return float(np.dot(a, b) / (n1 * n2)) if n1 and n2 else 0.0

    @staticmethod
    def _cosine_np(q_arr: Optional[np.ndarray], q_norm: float, doc_arr: Optional[np.ndarray]) -> float:
        if q_arr is None or doc_arr is None or q_norm == 0.0 or q_arr.shape != doc_arr.shape:
            return 0.0
        d_norm = float(np.linalg.norm(doc_arr))
        return float(np.dot(q_arr, doc_arr) / (q_norm * d_norm)) if d_norm else 0.0

    @staticmethod
    def _keyword_overlap_score(query_text: Optional[str], doc_text: str) -> float:
        if not query_text:
            return 0.0
        q_tokens = set(_TOKEN_RE.findall(query_text.lower()))
        d_tokens = set(_TOKEN_RE.findall(doc_text.lower()))
        if not q_tokens or not d_tokens:
            return 0.0
        return len(q_tokens & d_tokens) / len(q_tokens)

    @staticmethod
    def _row_params(
        doc_id: str,
        text: str,
        embedding: List[float],
        metadata: Optional[Dict[str, Any]],
    ) -> tuple:
        meta = metadata or {}
        cat = str(meta["category"]) if meta.get("category") is not None else None
        vault_id = str(meta["vault_id"]) if meta.get("vault_id") is not None else None
        file_id = str(meta["file_id"]) if meta.get("file_id") is not None else None
        updated_at = float(meta.get("updated_at") or meta.get("created_at") or 0.0)
        blob = _encode_float32_blob(embedding)
        return (doc_id, text, blob, json.dumps(meta), cat, vault_id, file_id, updated_at)

    async def upsert_vector(
        self,
        doc_id: str,
        text: str,
        embedding: List[float],
        metadata: Optional[Dict[str, Any]] = None,
    ) -> None:
        params = self._row_params(doc_id, text, embedding, metadata)
        await asyncio.to_thread(self.driver.execute, _UPSERT_VECTOR_SQL, params)

    def _upsert_vectors_batch_sync(self, items: List[Dict[str, Any]]) -> None:
        if not items:
            return
        with self.driver.transaction(immediate=True):
            for item in items:
                params = self._row_params(
                    doc_id=item["doc_id"],
                    text=item["text"],
                    embedding=item.get("embedding") or [],
                    metadata=item.get("metadata"),
                )
                self.driver.execute(_UPSERT_VECTOR_SQL, params)

    async def upsert_vectors_batch(self, items: List[Dict[str, Any]]) -> None:
        if not items:
            return
        await asyncio.to_thread(self._upsert_vectors_batch_sync, items)

    async def get_vector(self, doc_id: str) -> Optional[Dict[str, Any]]:
        row = await asyncio.to_thread(
            self.driver.fetch_one,
            "SELECT doc_id, text, metadata_json FROM vector_documents WHERE doc_id = ?",
            (doc_id,),
        )
        if not row:
            return None
        return {
            "doc_id": row["doc_id"],
            "text": row["text"],
            "metadata": _safe_json_loads(row.get("metadata_json"), {}),
        }

    async def get_vectors_by_file(
        self,
        vault_id: str,
        file_id: str,
        limit: Optional[int] = None,
    ) -> List[Dict[str, Any]]:
        sql = (
            "SELECT doc_id, text, embedding_blob, embedding_json, metadata_json "
            "FROM vector_documents WHERE vault_id = ? AND file_id = ?"
        )
        rows = await asyncio.to_thread(self.driver.fetch_all, sql, (vault_id, file_id))
        items: List[Dict[str, Any]] = []
        for r in rows:
            meta = _safe_json_loads(r.get("metadata_json"), {})
            vec = _decode_row_vector(r)
            items.append({
                "doc_id": r["doc_id"],
                "text": r["text"],
                "metadata": meta,
                "embedding": vec.tolist() if vec is not None else [],
            })
        items.sort(key=lambda c: int((c.get("metadata") or {}).get("chunk_index", 0)))
        if limit is not None and int(limit) > 0:
            return items[: int(limit)]
        return items

    async def count_vectors(
        self,
        category: Optional[str] = None,
        exclude_categories: Optional[Tuple[str, ...]] = None,
    ) -> int:
        if category:
            row = await asyncio.to_thread(
                self.driver.fetch_one,
                "SELECT COUNT(*) AS cnt FROM vector_documents WHERE category = ?",
                (category,),
            )
            return int((row or {}).get("cnt") or 0)

        if exclude_categories:
            placeholders = ", ".join("?" for _ in exclude_categories)
            row = await asyncio.to_thread(
                self.driver.fetch_one,
                f"SELECT COUNT(*) AS cnt FROM vector_documents WHERE COALESCE(category, '') NOT IN ({placeholders})",
                tuple(exclude_categories),
            )
            return int((row or {}).get("cnt") or 0)

        row = await asyncio.to_thread(
            self.driver.fetch_one,
            "SELECT COUNT(*) AS cnt FROM vector_documents",
        )
        return int((row or {}).get("cnt") or 0)

    @staticmethod
    def _build_fts_match_expr(query_text: Optional[str]) -> Optional[str]:
        if not query_text:
            return None
        tokens = list(dict.fromkeys(_TOKEN_RE.findall(query_text.lower())))[:10]
        if not tokens:
            return None
        return " OR ".join(f'"{t}"' for t in tokens)

    @staticmethod
    def _build_scope_filters(
        alias: str,
        category: Optional[str],
        vault_id: Optional[str],
        file_ids: Optional[Collection[str]],
    ) -> Tuple[str, List[Any]]:
        clauses: List[str] = []
        params: List[Any] = []
        col = f"{alias}." if alias else ""
        if category:
            clauses.append(f"{col}category = ?")
            params.append(category)
        if vault_id:
            clauses.append(f"{col}vault_id = ?")
            params.append(vault_id)
        if file_ids:
            clean_ids = sorted(str(fid) for fid in file_ids if fid)
            if clean_ids:
                placeholders = ", ".join("?" for _ in clean_ids)
                clauses.append(f"{col}file_id IN ({placeholders})")
                params.extend(clean_ids)
        return (" AND ".join(clauses)), params

    def _query_fts_candidates_sync(
        self,
        match_expr: str,
        limit: int,
        category: Optional[str] = None,
        vault_id: Optional[str] = None,
        file_ids: Optional[Collection[str]] = None,
    ) -> List[Dict[str, Any]]:
        if self.driver.dialect != "sqlite":
            return []
        where_extra, extra_params = self._build_scope_filters("v", category, vault_id, file_ids)
        sql = (
            "SELECT v.doc_id, v.text, v.embedding_blob, v.embedding_json, v.metadata_json, "
            "bm25(vector_documents_fts) AS bm25_rank "
            "FROM vector_documents_fts "
            "JOIN vector_documents v ON v.rowid = vector_documents_fts.rowid "
            "WHERE vector_documents_fts MATCH ? "
        )
        if where_extra:
            sql += f"AND {where_extra} "
        sql += "ORDER BY bm25_rank ASC LIMIT ?"
        params: List[Any] = [match_expr, *extra_params, max(limit * 8, 40)]
        return self.driver.fetch_all(sql, tuple(params))

    async def search_similar(
        self,
        query_embedding: List[float],
        limit: int = 5,
        query_text: Optional[str] = None,
        category: Optional[str] = None,
        vault_id: Optional[str] = None,
        file_ids: Optional[Collection[str]] = None,
    ) -> List[Dict[str, Any]]:
        if limit <= 0:
            return []

        fts_candidates: List[Dict[str, Any]] = []
        match_expr = self._build_fts_match_expr(query_text)
        if match_expr and self.driver.dialect == "sqlite":
            try:
                fts_candidates = await asyncio.to_thread(
                    self._query_fts_candidates_sync,
                    match_expr,
                    limit,
                    category,
                    vault_id,
                    file_ids,
                )
            except Exception:
                fts_candidates = []

        bm25_scores: Dict[str, float] = {}
        rows: List[Dict[str, Any]] = []
        seen_ids: set[str] = set()
        for r in fts_candidates:
            doc_id = r["doc_id"]
            seen_ids.add(doc_id)
            raw_rank = float(r.get("bm25_rank") or 0.0)
            bm25_scores[doc_id] = min(1.0, abs(raw_rank) / (1.0 + abs(raw_rank))) if raw_rank < 0 else 0.0
            rows.append(r)

        if len(rows) < max(limit * 2, 10):
            where_sql, scope_params = self._build_scope_filters("", category, vault_id, file_ids)
            sql = "SELECT doc_id, text, embedding_blob, embedding_json, metadata_json FROM vector_documents "
            if where_sql:
                sql += f"WHERE {where_sql} "
            sql += "ORDER BY updated_at DESC"
            extra = await asyncio.to_thread(self.driver.fetch_all, sql, tuple(scope_params))
            for r in extra:
                if r["doc_id"] not in seen_ids:
                    rows.append(r)

        q_arr = np.asarray(query_embedding, dtype=np.float32) if query_embedding else None
        q_norm = float(np.linalg.norm(q_arr)) if q_arr is not None and q_arr.size > 0 else 0.0

        scored: List[Dict[str, Any]] = []
        for r in rows:
            meta = _safe_json_loads(r.get("metadata_json"), {})
            if category and meta.get("category") != category:
                continue

            doc_id = r["doc_id"]
            doc_arr = _decode_row_vector(r)
            cosine = self._cosine_np(q_arr, q_norm, doc_arr)
            kw = bm25_scores.get(doc_id)
            if kw is None:
                kw = self._keyword_overlap_score(query_text, r["text"])
            score = cosine if cosine > 0.0 else kw
            if cosine > 0.0 and kw > 0.0:
                score = min(1.0, max(cosine, 0.75 * cosine + 0.25 * kw))

            scored.append({
                "doc_id": doc_id,
                "text": r["text"],
                "metadata": meta,
                "similarity_score": score,
            })

        scored.sort(key=lambda x: x["similarity_score"], reverse=True)
        return scored[:limit]

    async def list_vectors(self, category: Optional[str] = None, limit: int = 50) -> List[Dict[str, Any]]:
        if limit <= 0:
            return []
        if category:
            rows = await asyncio.to_thread(
                self.driver.fetch_all,
                "SELECT doc_id, text, metadata_json FROM vector_documents "
                "WHERE category = ? ORDER BY updated_at DESC LIMIT ?",
                (category, limit),
            )
        else:
            rows = await asyncio.to_thread(
                self.driver.fetch_all,
                "SELECT doc_id, text, metadata_json FROM vector_documents "
                "ORDER BY updated_at DESC LIMIT ?",
                (limit,),
            )
        return [
            {
                "doc_id": r["doc_id"],
                "text": r["text"],
                "metadata": _safe_json_loads(r.get("metadata_json"), {}),
            }
            for r in rows
        ]

    async def delete_vector(self, doc_id: str) -> bool:
        count = await asyncio.to_thread(
            self.driver.execute,
            "DELETE FROM vector_documents WHERE doc_id = ?",
            (doc_id,),
        )
        return count > 0

    async def delete_vectors_by_prefix(self, prefix: str) -> int:
        cleaned = (prefix or "").strip()
        if not cleaned:
            return 0
        escaped = cleaned.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        return await asyncio.to_thread(
            self.driver.execute,
            "DELETE FROM vector_documents WHERE doc_id LIKE ? ESCAPE '\\'",
            (f"{escaped}%",),
        )
