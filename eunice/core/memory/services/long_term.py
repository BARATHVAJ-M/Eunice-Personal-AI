"""Long-Term & Skill Memory Manager (Middle Layer - 100% User-Controlled)."""
import hashlib
import time
from typing import Any, Dict, List, Optional

from eunice.core.memory.domain.guard import redact_sensitive_text, validate_safe_memory_text
from eunice.core.memory.domain.ports import IEmbeddingProvider, ILongTermStore
from eunice.core.memory.domain.schemas import MemoryCategory, MemoryPolicyConfig, MemoryRecord
from eunice.core.schemas.contracts import Message


class LongTermMemoryManager:
    """
    Stores and recalls user-explicit Facts, Skills/Habits, and Saved Chats.
    Never auto-saves unprompted chat messages.
    """

    def __init__(
        self,
        store: ILongTermStore,
        embedder: IEmbeddingProvider,
        policy: MemoryPolicyConfig,
    ):
        self._store = store
        self._embedder = embedder
        self._policy = policy

    @staticmethod
    def _build_deterministic_id(category: MemoryCategory, content: str) -> str:
        normalized = f"{category.value}:{content.strip().lower()}"
        return hashlib.sha256(normalized.encode("utf-8")).hexdigest()[:16]

    async def save_memory(
        self,
        content: str,
        category: MemoryCategory = MemoryCategory.FACT,
        doc_id: Optional[str] = None,
        extra_metadata: Optional[Dict[str, Any]] = None,
        allow_redact: bool = False,
    ) -> MemoryRecord:
        """Validates (or redacts snapshots), embeds, and saves a user-approved memory."""
        cleaned = (content or "").strip() if not allow_redact else redact_sensitive_text(content).strip()
        if not cleaned:
            raise ValueError("Cannot save empty memory text.")
        if not allow_redact:
            is_safe, reason = validate_safe_memory_text(cleaned)
            if not is_safe:
                raise ValueError(reason)

        now = time.time()
        target_id = doc_id or self._build_deterministic_id(category, cleaned)
        existing = await self._store.get_vector(target_id) if doc_id else None
        existing_meta = existing.get("metadata", {}) if isinstance(existing, dict) else {}
        created_at = float(existing_meta.get("created_at") or now)

        embedding = await self._embedder.get_embedding(cleaned)

        metadata: Dict[str, Any] = dict(extra_metadata or {})
        metadata.update({
            "category": category.value,
            "created_at": created_at,
            "updated_at": now,
            "embedding_model": self._policy.embedding_model_name,
            "embedding_dim": len(embedding),
        })
        await self._store.upsert_vector(
            doc_id=target_id,
            text=cleaned,
            embedding=embedding,
            metadata=metadata,
        )

        return MemoryRecord(
            doc_id=target_id,
            category=category,
            content=cleaned,
            created_at=created_at,
            updated_at=now,
            metadata=metadata,
        )

    async def save_chat_snapshot(self, conversation_id: str, messages: List[Message], title: str = "") -> MemoryRecord:
        """Formats and saves an entire conversation into Long-Term Memory when user clicks Save."""
        if not messages:
            raise ValueError("Cannot save an empty conversation to long-term memory.")

        clean_title = (title or "").strip() or conversation_id
        cap = min(20, max(1, int(self._policy.short_term_max_messages)))
        lines = [f"[{clean_title}]"]
        for msg in messages[-cap:]:
            lines.append(f"[{msg.role}]: {msg.content.strip()}")
        snapshot_text = "\n".join(lines)

        return await self.save_memory(
            content=snapshot_text,
            category=MemoryCategory.SAVED_CHAT,
            doc_id=f"chat-{conversation_id}",
            extra_metadata={
                "conversation_id": conversation_id,
                "title": clean_title,
                "message_count": len(messages),
            },
            allow_redact=True,
        )

    async def recall_relevant(
        self,
        query: str,
        category: Optional[MemoryCategory] = None,
        limit: Optional[int] = None,
        exclude_doc_id: Optional[str] = None,
        include_study: bool = False,
    ) -> List[MemoryRecord]:
        """Retrieves memories meeting the minimum relevance threshold."""
        cleaned_query = (query or "").strip()
        if not cleaned_query:
            return []

        top_k = self._policy.long_term_recall_limit if limit is None else max(0, int(limit))
        if top_k == 0:
            return []

        excluded_cats = (
            (MemoryCategory.STUDY_CHUNK.value, MemoryCategory.STUDY_SUMMARY.value)
            if (category is None and not include_study)
            else None
        )
        if await self._store.count_vectors(
            category=category.value if category else None,
            exclude_categories=excluded_cats,
        ) <= 0:
            return []

        query_embedding = await self._embedder.get_embedding(cleaned_query)
        fetch_limit = top_k + (1 if exclude_doc_id else 0) + (15 if (category is None and not include_study) else 0)
        raw_hits = await self._store.search_similar(
            query_embedding=query_embedding,
            limit=fetch_limit,
            query_text=cleaned_query,
            category=category.value if category else None,
        )

        recalled: List[MemoryRecord] = []
        for hit in raw_hits:
            hit_id = hit.get("doc_id")
            if not hit_id or (exclude_doc_id and hit_id == exclude_doc_id):
                continue
            meta = hit.get("metadata") or {}
            cat_str = meta.get("category", MemoryCategory.FACT.value)
            cat = MemoryCategory(cat_str) if cat_str in MemoryCategory._value2member_map_ else MemoryCategory.FACT
            if category is None and not include_study and cat in (MemoryCategory.STUDY_CHUNK, MemoryCategory.STUDY_SUMMARY):
                continue
            score = float(hit.get("similarity_score", 0.0))
            if score < self._policy.min_relevance_score:
                continue

            recalled.append(
                MemoryRecord(
                    doc_id=hit_id,
                    category=cat,
                    content=str(hit.get("text") or ""),
                    relevance_score=round(score, 3),
                    created_at=float(meta.get("created_at", 0.0)),
                    updated_at=float(meta.get("updated_at", 0.0)),
                    metadata=meta,
                )
            )
            if len(recalled) >= top_k:
                break
        return recalled

    async def list_memories(
        self,
        category: Optional[MemoryCategory] = None,
        limit: int = 50,
        include_study: bool = False,
    ) -> List[MemoryRecord]:
        """Lists saved memories for user review."""
        fetch_limit = limit if (category is not None or include_study) else max(limit * 4, limit + 50)
        rows = await self._store.list_vectors(
            category=category.value if category else None,
            limit=fetch_limit,
        )
        records: List[MemoryRecord] = []
        for r in rows:
            doc_id = r.get("doc_id")
            if not doc_id:
                continue
            meta = r.get("metadata") or {}
            cat_str = meta.get("category", MemoryCategory.FACT.value)
            cat = MemoryCategory(cat_str) if cat_str in MemoryCategory._value2member_map_ else MemoryCategory.FACT
            if category is None and not include_study and cat in (MemoryCategory.STUDY_CHUNK, MemoryCategory.STUDY_SUMMARY):
                continue
            records.append(
                MemoryRecord(
                    doc_id=doc_id,
                    category=cat,
                    content=str(r.get("text") or ""),
                    created_at=float(meta.get("created_at", 0.0)),
                    updated_at=float(meta.get("updated_at", 0.0)),
                    metadata=meta,
                )
            )
            if len(records) >= limit:
                break
        return records

    async def forget(self, doc_id: str) -> bool:
        """Deletes a saved long-term memory by ID."""
        return await self._store.delete_vector(doc_id)
