"""Unified Memory Facade (Middle Layer - Single Entrypoint for Short-Term & Long-Term)."""
from typing import List, Optional

from eunice.core.memory.domain.ports import IEmbeddingProvider, ILongTermStore, IShortTermStore
from eunice.core.memory.domain.schemas import MemoryCategory, MemoryPolicyConfig, MemoryRecord
from .long_term import LongTermMemoryManager
from .short_term import ShortTermMemoryManager


class UnifiedMemoryService:
    """Facade combining ShortTermMemoryManager and LongTermMemoryManager via DI."""

    def __init__(
        self,
        short_term_store: IShortTermStore,
        long_term_store: ILongTermStore,
        embedder: IEmbeddingProvider,
        policy: MemoryPolicyConfig,
    ):
        self.policy = policy
        self.short_term = ShortTermMemoryManager(store=short_term_store, policy=policy)
        self.long_term = LongTermMemoryManager(store=long_term_store, embedder=embedder, policy=policy)

    async def save_conversation_to_long_term(self, conversation_id: str, title: str = "") -> MemoryRecord:
        """Explicit user action: pins the chat (exempt from TTL) and saves it to Long-Term Memory."""
        messages = await self.short_term.get_recent_messages(conversation_id, limit=self.policy.short_term_max_messages)
        resolved_title = (title or "").strip()
        if not resolved_title:
            conv = await self.short_term.get_conversation(conversation_id)
            if conv and conv.get("title"):
                resolved_title = str(conv["title"]).strip()
        record = await self.long_term.save_chat_snapshot(conversation_id, messages, title=resolved_title)
        await self.short_term.pin_conversation(conversation_id, pinned=True)
        return record

    async def build_memory_context(self, query: str, conversation_id: Optional[str] = None) -> str:
        """Formats top relevant long-term/skill memories for injection into System Prompt."""
        exclude_id = f"chat-{conversation_id}" if conversation_id else None
        memories: List[MemoryRecord] = await self.long_term.recall_relevant(query, exclude_doc_id=exclude_id)
        if not memories:
            return ""
        lines = ["Relevant Saved Memories:"]
        for mem in memories:
            lines.append(f"- [{mem.category.value}] {mem.content}")
        return "\n".join(lines)

    async def forget_memory(self, doc_id: str) -> bool:
        """Deletes a saved memory and unpins the matching conversation if it was a saved_chat."""
        deleted = await self.long_term.forget(doc_id)
        if deleted and doc_id.startswith("chat-"):
            conv_id = doc_id[len("chat-"):]
            if conv_id:
                await self.short_term.pin_conversation(conv_id, pinned=False)
        return deleted
